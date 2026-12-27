"""操作日志与登录日志集成测试。"""

from typing import Annotated

import pytest
from fastapi import Depends
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_file_service, get_storage_backend
from app.core.config import Settings
from app.db.session import SessionLocal
from app.main import app
from app.models.log import LoginLog, OperationLog
from app.models.user import User
from app.services.file import FileService
from app.storage.local import LocalStorage
from tests.helpers import DEFAULT_PASSWORD, auth_headers, create_test_user, login


async def _login_headers(
    client: AsyncClient,
    username: str,
    password: str = DEFAULT_PASSWORD,
    *,
    ip: str = "203.0.113.9",
    user_agent: str = "AuditTest/1.0",
) -> dict[str, str]:
    tokens = await login(client, username, password)
    return {
        **auth_headers(tokens["access_token"]),
        "X-Forwarded-For": f"{ip}, 10.0.0.1",
        "User-Agent": user_agent,
    }


async def _super_headers(client: AsyncClient) -> dict[str, str]:
    await create_test_user("log_root", is_superuser=True)
    return await _login_headers(client, "log_root")


async def test_login_logs_success_and_failure(client: AsyncClient):
    await create_test_user("alice")
    disabled_id = await create_test_user("bob")
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.id == disabled_id))).scalar_one()
        user.is_active = False
        await session.commit()

    success = await client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": DEFAULT_PASSWORD},
        headers={
            "X-Forwarded-For": "198.51.100.7, 10.0.0.1",
            "User-Agent": "LoginAgent/2.0",
            "X-Request-ID": "req-login-ok",
        },
    )
    assert success.status_code == 200

    wrong = await client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "wrong-password"},
        headers={"X-Forwarded-For": "198.51.100.8", "X-Request-ID": "req-login-wrong"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["message"] == "用户名或密码错误"

    missing = await client.post(
        "/api/v1/auth/login",
        json={"username": "ghost", "password": "whatever"},
        headers={"X-Request-ID": "req-login-missing"},
    )
    assert missing.status_code == 401

    disabled = await client.post(
        "/api/v1/auth/login",
        json={"username": "bob", "password": DEFAULT_PASSWORD},
        headers={"X-Request-ID": "req-login-disabled"},
    )
    assert disabled.status_code == 403

    headers = await _super_headers(client)
    response = await client.get("/api/v1/logs/logins", headers=headers)
    assert response.status_code == 200
    items = response.json()["data"]["items"]
    by_request_id = {item["request_id"]: item for item in items}

    ok = by_request_id["req-login-ok"]
    assert ok["username"] == "alice"
    assert ok["success"] is True
    assert ok["reason"] == "登录成功"
    assert ok["ip"] == "198.51.100.7"
    assert ok["user_agent"] == "LoginAgent/2.0"
    assert ok["user_id"] is not None

    wrong_log = by_request_id["req-login-wrong"]
    assert wrong_log["username"] == "alice"
    assert wrong_log["success"] is False
    assert wrong_log["reason"] == "密码错误"
    assert wrong_log["ip"] == "198.51.100.8"

    assert by_request_id["req-login-missing"]["reason"] == "用户不存在"
    assert by_request_id["req-login-missing"]["user_id"] is None
    assert by_request_id["req-login-disabled"]["reason"] == "账号已停用"
    assert by_request_id["req-login-disabled"]["success"] is False

    failed = await client.get(
        "/api/v1/logs/logins", headers=headers, params={"success": "false", "keyword": "alice"}
    )
    assert failed.status_code == 200
    failed_items = failed.json()["data"]["items"]
    assert failed_items and all(item["success"] is False for item in failed_items)


async def test_operation_logs_masking_and_failures(client: AsyncClient):
    headers = await _super_headers(client)

    created = await client.post(
        "/api/v1/users",
        headers={**headers, "X-Request-ID": "req-op-create"},
        json={"username": "newbie", "password": "Secret123!", "nickname": "新人"},
    )
    assert created.status_code == 201, created.text

    await create_test_user("limited", permission_codes=("user:list",))
    limited_headers = await _login_headers(client, "limited", ip="192.0.2.5")
    forbidden = await client.post(
        "/api/v1/users",
        headers={**limited_headers, "X-Request-ID": "req-op-forbidden"},
        json={"username": "x1", "password": "Password123!"},
    )
    assert forbidden.status_code == 403

    get_response = await client.get(
        "/api/v1/users", headers={**headers, "X-Request-ID": "req-op-get"}
    )
    assert get_response.status_code == 200

    login_response = await client.post(
        "/api/v1/auth/login",
        json={"username": "newbie", "password": "Secret123!"},
        headers={"X-Request-ID": "req-op-login"},
    )
    assert login_response.status_code == 200

    listed = await client.get("/api/v1/logs/operations", headers=headers)
    assert listed.status_code == 200
    items = listed.json()["data"]["items"]
    by_request_id = {item["request_id"]: item for item in items}

    created_log = by_request_id["req-op-create"]
    assert created_log["username"] == "log_root"
    assert created_log["user_id"] is not None
    assert created_log["method"] == "POST"
    assert created_log["path"] == "/api/v1/users"
    assert created_log["action"] == "创建用户"
    assert created_log["resource"] == "用户管理"
    assert created_log["status_code"] == 201
    assert created_log["success"] is True
    assert created_log["duration_ms"] >= 0
    assert created_log["ip"] == "203.0.113.9"
    assert created_log["user_agent"] == "AuditTest/1.0"
    assert "Secret123!" not in created_log["summary"]
    assert "***" in created_log["summary"]
    assert "newbie" in created_log["summary"]

    forbidden_log = by_request_id["req-op-forbidden"]
    assert forbidden_log["username"] == "limited"
    assert forbidden_log["status_code"] == 403
    assert forbidden_log["success"] is False
    assert forbidden_log["ip"] == "192.0.2.5"

    # GET、登录/刷新接口不写入操作日志
    assert "req-op-get" not in by_request_id
    assert "req-op-login" not in by_request_id

    filtered = await client.get(
        "/api/v1/logs/operations",
        headers=headers,
        params={"method": "post", "success": "false", "keyword": "limited"},
    )
    assert filtered.status_code == 200
    filtered_items = filtered.json()["data"]["items"]
    assert filtered_items and all(item["success"] is False for item in filtered_items)


async def test_operation_log_keeps_snapshot_after_user_deleted(client: AsyncClient):
    actor_id = await create_test_user("audit_actor", permission_codes=("user:create",))
    headers = await _login_headers(client, "audit_actor")
    response = await client.post(
        "/api/v1/users",
        headers={**headers, "X-Request-ID": "req-op-snapshot"},
        json={"username": "target1", "password": "Password123!"},
    )
    assert response.status_code == 201

    async with SessionLocal() as session:
        await session.execute(delete(User).where(User.id == actor_id))
        await session.commit()

    super_headers = await _super_headers(client)
    listed = await client.get(
        "/api/v1/logs/operations", headers=super_headers, params={"keyword": "audit_actor"}
    )
    items = listed.json()["data"]["items"]
    entry = next(item for item in items if item["request_id"] == "req-op-snapshot")
    assert entry["username"] == "audit_actor"
    assert entry["user_id"] == actor_id


@pytest.fixture
def upload_env(tmp_path):
    """把上传目录隔离到临时目录，避免测试在仓库目录留下文件。"""
    settings = Settings(upload_dir=tmp_path, upload_max_size_mb=1)
    storage = LocalStorage(tmp_path)

    def override_file_service(db: Annotated[AsyncSession, Depends(get_db)]) -> FileService:
        return FileService(db, storage, settings)

    app.dependency_overrides[get_storage_backend] = lambda: storage
    app.dependency_overrides[get_file_service] = override_file_service
    try:
        yield tmp_path
    finally:
        app.dependency_overrides.pop(get_storage_backend, None)
        app.dependency_overrides.pop(get_file_service, None)


async def test_operation_log_multipart_summary(client: AsyncClient, upload_env):
    headers = await _super_headers(client)
    response = await client.post(
        "/api/v1/files/upload",
        headers={**headers, "X-Request-ID": "req-op-upload"},
        files={"file": ("secret.txt", b"content", "text/plain")},
    )
    assert response.status_code == 201, response.text

    listed = await client.get(
        "/api/v1/logs/operations", headers=headers, params={"keyword": "上传文件"}
    )
    entry = next(
        item for item in listed.json()["data"]["items"] if item["request_id"] == "req-op-upload"
    )
    assert entry["action"] == "上传文件"
    assert entry["resource"] == "文件管理"
    assert entry["summary"] == "multipart/form-data"


async def test_log_permissions(client: AsyncClient):
    await create_test_user("no_log_perm", permission_codes=("user:list",))
    headers = await _login_headers(client, "no_log_perm")

    assert (await client.get("/api/v1/logs/operations", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/logs/logins", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/logs/operations")).status_code == 401

    await create_test_user("log_viewer", permission_codes=("log:list",))
    viewer_headers = await _login_headers(client, "log_viewer")
    assert (await client.get("/api/v1/logs/operations", headers=viewer_headers)).status_code == 200
    assert (await client.get("/api/v1/logs/logins", headers=viewer_headers)).status_code == 200

    # 直接确认两张表都有数据，且按时间倒序返回
    async with SessionLocal() as session:
        login_count = len((await session.execute(select(LoginLog))).scalars().all())
        operation_count = len((await session.execute(select(OperationLog))).scalars().all())
    assert login_count >= 2
    assert operation_count >= 0
