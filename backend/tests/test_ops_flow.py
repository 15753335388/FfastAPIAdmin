"""运维发布中心测试：脱敏配置、加密存储、GitHub Actions 代理与 Secrets 同步。"""

import base64
import json

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi import Depends
from nacl import public as nacl_public
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_ops_service
from app.core.crypto import decrypt_secret
from app.db.session import SessionLocal
from app.main import app
from app.models.ops import OpsConfig
from app.services.ops import OpsService
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    return auth_headers((await login(client, "root"))["access_token"])


def _make_ssh_key() -> tuple[str, str]:
    key = ed25519.Ed25519PrivateKey.generate()
    private = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.OpenSSH,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public = (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.OpenSSH,
            format=serialization.PublicFormat.OpenSSH,
        )
        .decode("utf-8")
    )
    return private, public


async def test_ops_config_masking_encryption_and_permissions(client, monkeypatch):
    headers = await _super_headers(client)
    await create_test_user("viewer", permission_codes=("ops:read",))
    viewer_headers = auth_headers((await login(client, "viewer"))["access_token"])
    await create_test_user("nobody")
    nobody_headers = auth_headers((await login(client, "nobody"))["access_token"])

    assert (await client.get("/api/v1/ops/config", headers=nobody_headers)).status_code == 403
    initial = await client.get("/api/v1/ops/config", headers=viewer_headers)
    assert initial.status_code == 200, initial.text
    data = initial.json()["data"]
    assert data["has_github_token"] is False
    assert data["github_workflow"] == "ci-cd.yml"
    assert data["deploy_port"] == 22
    assert data["cors_origins"] == []

    private_key, public_key = _make_ssh_key()
    secret_token = "ghp_test_token_should_not_leak"
    secret_smtp = "smtp-secret-value"
    secret_ssh_pass = "ssh-password-value"
    payload = {
        "github_owner": "15753335388",
        "github_repo": "FfastAPIAdmin",
        "github_token": secret_token,
        "deploy_host": "8.146.233.132",
        "deploy_user": "root",
        "deploy_auth_type": "key",
        "deploy_ssh_key": private_key,
        "deploy_ssh_password": secret_ssh_pass,
        "email_backend": "smtp",
        "smtp_host": "smtp.example.com",
        "smtp_username": "mailer",
        "smtp_password": secret_smtp,
        "smtp_from": "admin@example.com",
        "smtp_start_tls": True,
        "smtp_use_tls": False,
        "cors_origins": ["http://8.146.233.132/", "http://localhost:5173"],
    }
    forbidden = await client.patch("/api/v1/ops/config", headers=viewer_headers, json=payload)
    assert forbidden.status_code == 403

    updated = await client.patch("/api/v1/ops/config", headers=headers, json=payload)
    assert updated.status_code == 200, updated.text
    body_text = updated.text
    for secret in (secret_token, secret_smtp, secret_ssh_pass, "BEGIN OPENSSH PRIVATE KEY"):
        assert secret not in body_text
    out = updated.json()["data"]
    assert out["has_github_token"] is True
    assert out["has_ssh_key"] is True
    assert out["has_ssh_password"] is True
    assert out["has_smtp_password"] is True
    assert out["ssh_public_key"] == public_key
    assert out["cors_origins"] == ["http://8.146.233.132", "http://localhost:5173"]

    async with SessionLocal() as session:
        row = (await session.execute(select(OpsConfig))).scalar_one()
    assert row.github_token_enc != secret_token
    assert row.deploy_ssh_key_enc != private_key
    assert decrypt_secret(row.github_token_enc) == secret_token
    assert decrypt_secret(row.deploy_ssh_key_enc) == private_key.strip()
    assert decrypt_secret(row.smtp_password_enc) == secret_smtp
    assert decrypt_secret(row.deploy_ssh_password_enc) == secret_ssh_pass

    # 留空不修改已有密钥；显式 clear 才清空
    keep = await client.patch(
        "/api/v1/ops/config", headers=headers, json={"github_token": "", "deploy_host": "1.2.3.4"}
    )
    assert keep.status_code == 200
    assert keep.json()["data"]["has_github_token"] is True
    assert keep.json()["data"]["deploy_host"] == "1.2.3.4"
    cleared = await client.patch(
        "/api/v1/ops/config", headers=headers, json={"clear_github_token": True}
    )
    assert cleared.status_code == 200
    assert cleared.json()["data"]["has_github_token"] is False

    # 校验：TLS 互斥、smtp 必填、非法 CORS、非法私钥
    bad_tls = await client.patch(
        "/api/v1/ops/config",
        headers=headers,
        json={"smtp_use_tls": True, "smtp_start_tls": True},
    )
    assert bad_tls.status_code == 422
    bad_smtp = await client.patch(
        "/api/v1/ops/config",
        headers=headers,
        json={"email_backend": "smtp", "smtp_host": None, "smtp_from": None},
    )
    assert bad_smtp.status_code == 400
    bad_cors = await client.patch(
        "/api/v1/ops/config", headers=headers, json={"cors_origins": ["*"]}
    )
    assert bad_cors.status_code == 422
    bad_key = await client.patch(
        "/api/v1/ops/config", headers=headers, json={"deploy_ssh_key": "not-a-private-key"}
    )
    assert bad_key.status_code == 400

    # 未配置 OPS_SECRET_KEY 时拒绝保存敏感字段
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(
        "app.core.crypto.get_settings",
        lambda: settings.model_copy(update={"ops_secret_key": None}),
    )
    no_key = await client.patch(
        "/api/v1/ops/config", headers=headers, json={"github_token": "another-token"}
    )
    assert no_key.status_code == 400
    assert "OPS_SECRET_KEY" in no_key.json()["message"]


def _github_transport(private_key: nacl_public.PrivateKey) -> tuple[httpx.MockTransport, dict]:
    public_b64 = base64.b64encode(bytes(private_key.public_key)).decode()
    state: dict = {"secrets": {}, "dispatches": [], "reruns": []}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        if path.endswith("/actions/secrets/public-key") and method == "GET":
            return httpx.Response(200, json={"key_id": "kid-1", "key": public_b64})
        if "/actions/secrets/" in path and method == "PUT":
            name = path.rsplit("/", 1)[-1]
            body = json.loads(request.content)
            sealed = base64.b64decode(body["encrypted_value"])
            plain = nacl_public.SealedBox(private_key).decrypt(sealed).decode()
            state["secrets"][name] = plain
            state["key_id"] = body["key_id"]
            return httpx.Response(204)
        if path.endswith("/dispatches") and method == "POST":
            state["dispatches"].append(json.loads(request.content))
            return httpx.Response(204)
        if path.endswith("/rerun-failed-jobs") and method == "POST":
            state["reruns"].append(("failed", path))
            return httpx.Response(201, json={})
        if path.endswith("/rerun") and method == "POST":
            state["reruns"].append(("all", path))
            return httpx.Response(201, json={})
        if "/actions/workflows/" in path and path.endswith("/runs") and method == "GET":
            workflow = path.split("/actions/workflows/")[1].rsplit("/runs", 1)[0]
            return httpx.Response(
                200,
                json={
                    "total_count": 1,
                    "workflow_runs": [
                        {
                            "id": 9001,
                            "run_number": 12,
                            "name": "CI/CD",
                            "path": f".github/workflows/{workflow}",
                            "event": "workflow_dispatch",
                            "head_branch": "main",
                            "head_sha": "abcdef1234567",
                            "display_title": "deploy",
                            "status": "queued",
                            "conclusion": None,
                            "html_url": "https://github.com/o/r/actions/runs/9001",
                            "created_at": "2026-12-28T08:00:00Z",
                            "updated_at": "2026-12-28T08:00:01Z",
                            "triggering_actor": {"login": "admin"},
                        }
                    ],
                },
            )
        if "/actions/runs" in path and path.endswith("/jobs") and method == "GET":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 1,
                            "name": "backend",
                            "status": "completed",
                            "conclusion": "success",
                            "started_at": "2026-12-28T08:00:00Z",
                            "completed_at": "2026-12-28T08:01:00Z",
                            "html_url": "https://github.com/o/r/actions/runs/9001/job/1",
                            "steps": [
                                {
                                    "number": 1,
                                    "name": "checkout",
                                    "status": "completed",
                                    "conclusion": "success",
                                }
                            ],
                        }
                    ]
                },
            )
        if path.endswith("/actions/runs") and method == "GET":
            return httpx.Response(
                200,
                json={
                    "total_count": 1,
                    "workflow_runs": [
                        {
                            "id": 9002,
                            "name": "Other",
                            "path": ".github/workflows/other.yml",
                            "event": "push",
                            "head_branch": "main",
                            "head_sha": "1234567890ab",
                            "status": "completed",
                            "conclusion": "success",
                            "html_url": "https://github.com/o/r/actions/runs/9002",
                            "actor": {"login": "someone"},
                        }
                    ],
                },
            )
        return httpx.Response(404, json={"message": "not found"})

    return httpx.MockTransport(handler), state


async def test_ops_pipeline_and_secret_sync_with_mock_github(client):
    headers = await _super_headers(client)
    private_key = nacl_public.PrivateKey.generate()
    transport, state = _github_transport(private_key)

    def override(db: AsyncSession = Depends(get_db)) -> OpsService:
        return OpsService(db, github_transport=transport)

    app.dependency_overrides[get_ops_service] = override
    try:
        # 未配置时触发/查询返回明确 400
        not_ready = await client.post(
            "/api/v1/ops/pipeline/runs", headers=headers, json={"workflow": "ci-cd"}
        )
        assert not_ready.status_code == 400

        ssh_private, _ = _make_ssh_key()
        saved = await client.patch(
            "/api/v1/ops/config",
            headers=headers,
            json={
                "github_owner": "owner",
                "github_repo": "repo",
                "github_token": "token-value",
                "deploy_host": "8.8.8.8",
                "deploy_port": 2222,
                "deploy_user": "root",
                "deploy_auth_type": "key",
                "deploy_ssh_key": ssh_private,
                "deploy_ssh_password": "ssh-secret",
                "email_backend": "smtp",
                "smtp_host": "smtp.example.com",
                "smtp_port": 465,
                "smtp_username": "mailer",
                "smtp_password": "smtp-secret",
                "smtp_from": "admin@example.com",
                "smtp_from_name": "Admin",
                "smtp_use_tls": True,
                "smtp_start_tls": False,
                "smtp_timeout": 20,
                "cors_origins": ["https://admin.example.com"],
            },
        )
        assert saved.status_code == 200, saved.text

        sync = await client.post("/api/v1/ops/config/sync-secrets", headers=headers)
        assert sync.status_code == 200, sync.text
        synced = sync.json()["data"]["synced"]
        expected = {
            "DEPLOY_HOST": "8.8.8.8",
            "DEPLOY_PORT": "2222",
            "DEPLOY_USER": "root",
            "DEPLOY_AUTH_METHOD": "key",
            "DEPLOY_SSH_KEY": ssh_private.strip(),
            "DEPLOY_SSH_PASSWORD": "ssh-secret",
            "EMAIL_BACKEND": "smtp",
            "SMTP_HOST": "smtp.example.com",
            "SMTP_PORT": "465",
            "SMTP_USERNAME": "mailer",
            "SMTP_PASSWORD": "smtp-secret",
            "SMTP_FROM": "admin@example.com",
            "SMTP_FROM_NAME": "Admin",
            "SMTP_USE_TLS": "true",
            "SMTP_START_TLS": "false",
            "SMTP_TIMEOUT": "20",
            "CORS_ORIGINS": '["https://admin.example.com"]',
        }
        assert state["secrets"] == expected
        assert set(synced) == set(expected)
        assert state["key_id"] == "kid-1"

        cfg = (await client.get("/api/v1/ops/config", headers=headers)).json()["data"]
        assert cfg["last_sync_status"] == "success"
        assert cfg["last_sync_at"] is not None

        runs = await client.get(
            "/api/v1/ops/pipeline/runs",
            headers=headers,
            params={"workflow": "ci-cd", "branch": "main", "status": "queued"},
        )
        assert runs.status_code == 200, runs.text
        page = runs.json()["data"]
        assert page["total"] == 1
        run = page["items"][0]
        assert run["id"] == 9001
        assert run["event"] == "workflow_dispatch"
        assert run["actor"] == "admin"

        all_runs = await client.get("/api/v1/ops/pipeline/runs", headers=headers)
        assert all_runs.json()["data"]["items"][0]["id"] == 9002

        detail = await client.get("/api/v1/ops/pipeline/runs/9001", headers=headers)
        assert detail.status_code == 200
        jobs = detail.json()["data"]["jobs"]
        assert jobs[0]["name"] == "backend"
        assert jobs[0]["steps"][0]["name"] == "checkout"

        trigger = await client.post(
            "/api/v1/ops/pipeline/runs",
            headers=headers,
            json={"workflow": "ci-cd", "deploy": True, "ref": "main"},
        )
        assert trigger.status_code == 200, trigger.text
        assert trigger.json()["data"]["run_id"] == 9001
        assert state["dispatches"][-1] == {"ref": "main", "inputs": {"deploy": "true"}}

        ops_trigger = await client.post(
            "/api/v1/ops/pipeline/runs",
            headers=headers,
            json={"workflow": "ops", "operation": "test-connection"},
        )
        assert ops_trigger.status_code == 200, ops_trigger.text
        assert state["dispatches"][-1] == {
            "ref": "main",
            "inputs": {"operation": "test-connection"},
        }
        cfg_after = (await client.get("/api/v1/ops/config", headers=headers)).json()["data"]
        assert cfg_after["last_test_run_id"] == 9001

        rerun = await client.post(
            "/api/v1/ops/pipeline/runs/9001/rerun",
            headers=headers,
            json={"failed_only": False},
        )
        assert rerun.status_code == 200
        assert state["reruns"][-1][0] == "all"

        ops_without_operation = await client.post(
            "/api/v1/ops/pipeline/runs",
            headers=headers,
            json={"workflow": "ops"},
        )
        assert ops_without_operation.status_code == 422
    finally:
        app.dependency_overrides.pop(get_ops_service, None)


async def test_github_api_errors_mapped_without_401(client):
    headers = await _super_headers(client)
    await client.patch(
        "/api/v1/ops/config",
        headers=headers,
        json={"github_owner": "owner", "github_repo": "repo", "github_token": "bad-token"},
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})

    transport = httpx.MockTransport(handler)

    def override(db: AsyncSession = Depends(get_db)) -> OpsService:
        return OpsService(db, github_transport=transport)

    app.dependency_overrides[get_ops_service] = override
    try:
        response = await client.get("/api/v1/ops/pipeline/runs", headers=headers)
        assert response.status_code == 502
        assert "Token" in response.json()["message"]
        # 不能返回 401，避免前端误判自身登录过期
        assert response.status_code != 401
    finally:
        app.dependency_overrides.pop(get_ops_service, None)
