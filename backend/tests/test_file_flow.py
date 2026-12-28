"""文件上传存储模块集成测试：覆盖上传、列表、下载/预览、删除、权限与一致性。"""

import hashlib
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
from app.models.file import FileRecord
from app.models.user import User
from app.services.file import FileService
from app.storage.local import LocalStorage
from tests.helpers import auth_headers, create_test_user, login


@pytest.fixture
def upload_env(tmp_path):
    """把上传目录隔离到临时目录，并用 1MB 上限便于测试超限场景。"""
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


async def _upload(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    filename: str = "hello.txt",
    content: bytes = b"hello world",
    content_type: str = "text/plain",
    biz_type: str | None = None,
):
    data = {"biz_type": biz_type} if biz_type else {}
    return await client.post(
        "/api/v1/files/upload",
        headers=headers,
        files={"file": (filename, content, content_type)},
        data=data,
    )


async def _login_superuser(client: AsyncClient) -> dict[str, str]:
    await create_test_user("file_root", is_superuser=True)
    tokens = await login(client, "file_root")
    return auth_headers(tokens["access_token"])


async def test_upload_list_download_delete_flow(client: AsyncClient, upload_env):
    tmp_path = upload_env
    headers = await _login_superuser(client)

    response = await _upload(
        client,
        headers,
        filename="测试 文档.txt",
        content=b"hello world",
        biz_type="avatar",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["code"] == 0
    record = body["data"]
    assert record["original_name"] == "测试 文档.txt"
    assert record["content_type"] == "text/plain"
    assert record["size"] == 11
    assert record["sha256"] == hashlib.sha256(b"hello world").hexdigest()
    assert record["biz_type"] == "avatar"
    assert record["previewable"] is False
    assert record["uploader_id"] is not None
    assert "storage_key" not in record and "stored_name" not in record

    stored_files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert len(stored_files) == 1
    assert stored_files[0].name.endswith(".txt")

    listed = await client.get("/api/v1/files", headers=headers, params={"keyword": "测试"})
    assert listed.status_code == 200
    page = listed.json()["data"]
    assert page["total"] == 1
    assert page["items"][0]["id"] == record["id"]

    filtered = await client.get(
        "/api/v1/files", headers=headers, params={"content_type": "application/pdf"}
    )
    assert filtered.json()["data"]["total"] == 0

    detail = await client.get(f"/api/v1/files/{record['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["data"]["id"] == record["id"]

    downloaded = await client.get(f"/api/v1/files/{record['id']}/download", headers=headers)
    assert downloaded.status_code == 200
    assert downloaded.content == b"hello world"
    assert "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"

    inline_txt = await client.get(
        f"/api/v1/files/{record['id']}/download",
        headers=headers,
        params={"inline": "true"},
    )
    assert inline_txt.status_code == 400
    assert inline_txt.json()["code"] == 40000

    deleted = await client.delete(f"/api/v1/files/{record['id']}", headers=headers)
    assert deleted.status_code == 200
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []

    assert (await client.get(f"/api/v1/files/{record['id']}", headers=headers)).status_code == 404
    deleted_again = await client.delete(f"/api/v1/files/{record['id']}", headers=headers)
    assert deleted_again.status_code == 404
    assert (await client.get("/api/v1/files", headers=headers)).json()["data"]["total"] == 0


async def test_upload_image_inline_and_server_mime(client: AsyncClient, upload_env):
    headers = await _login_superuser(client)
    # 客户端伪造 Content-Type，服务端仍按扩展名推导为 image/png
    response = await _upload(
        client,
        headers,
        filename="avatar.PNG",
        content=b"fake-png-bytes",
        content_type="text/html",
    )
    assert response.status_code == 201, response.text
    record = response.json()["data"]
    assert record["content_type"] == "image/png"
    assert record["previewable"] is True

    inline = await client.get(
        f"/api/v1/files/{record['id']}/download",
        headers=headers,
        params={"inline": "true"},
    )
    assert inline.status_code == 200
    assert inline.headers["content-type"].startswith("image/png")
    assert inline.headers["content-disposition"].startswith("inline")
    assert inline.content == b"fake-png-bytes"


async def test_upload_validation(client: AsyncClient, upload_env):
    tmp_path = upload_env
    headers = await _login_superuser(client)

    for filename in ("evil.exe", "page.html", "vector.svg", "script.js", "noext"):
        rejected = await _upload(client, headers, filename=filename)
        assert rejected.status_code == 415, (filename, rejected.text)
        assert rejected.json()["code"] == 41500

    empty = await _upload(client, headers, filename="empty.txt", content=b"")
    assert empty.status_code == 400

    too_large = await _upload(client, headers, filename="big.txt", content=b"x" * (1024 * 1024 + 1))
    assert too_large.status_code == 413
    assert too_large.json()["code"] == 41300
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []
    assert (await client.get("/api/v1/files", headers=headers)).json()["data"]["total"] == 0

    # 大写扩展名归一化后允许上传
    upper = await _upload(client, headers, filename="README.TXT", content=b"ok")
    assert upper.status_code == 201
    assert upper.json()["data"]["content_type"] == "text/plain"

    # 路径穿越只影响展示名，不会影响存储位置
    for raw_name in ("../../evil.txt", "..\\evil.txt", "bad\r\nname.txt"):
        uploaded = await _upload(client, headers, filename=raw_name, content=b"safe")
        assert uploaded.status_code == 201, (raw_name, uploaded.text)
        original_name = uploaded.json()["data"]["original_name"]
        assert "/" not in original_name and "\\" not in original_name
        assert "\r" not in original_name and "\n" not in original_name


async def test_permissions_and_missing_content(client: AsyncClient, upload_env):
    tmp_path = upload_env
    await create_test_user("file_list_only", permission_codes=("file:list",))
    await create_test_user("file_reader", permission_codes=("file:read",))
    await create_test_user("file_uploader", permission_codes=("file:upload", "file:read"))
    super_headers = await _login_superuser(client)

    uploaded = await _upload(client, super_headers, filename="doc.txt", content=b"content")
    file_id = uploaded.json()["data"]["id"]

    list_only = auth_headers((await login(client, "file_list_only"))["access_token"])
    reader = auth_headers((await login(client, "file_reader"))["access_token"])
    uploader = auth_headers((await login(client, "file_uploader"))["access_token"])

    assert (await client.get("/api/v1/files", headers=list_only)).status_code == 200
    assert (await _upload(client, list_only)).status_code == 403
    assert (
        await client.get(f"/api/v1/files/{file_id}/download", headers=list_only)
    ).status_code == 403
    assert (await client.delete(f"/api/v1/files/{file_id}", headers=list_only)).status_code == 403

    assert (
        await client.get(f"/api/v1/files/{file_id}/download", headers=reader)
    ).status_code == 200
    assert (await client.get("/api/v1/files", headers=reader)).status_code == 403

    assert (await _upload(client, uploader)).status_code == 201
    assert (await client.get("/api/v1/files/upload-options", headers=uploader)).status_code == 200

    anonymous = await client.get(f"/api/v1/files/{file_id}/download")
    assert anonymous.status_code == 401

    # 物理文件丢失时下载返回 410，删除仍可成功
    for path in tmp_path.rglob("*.txt"):
        if path.read_bytes() == b"content":
            path.unlink()
    missing = await client.get(f"/api/v1/files/{file_id}/download", headers=super_headers)
    assert missing.status_code == 410
    assert missing.json()["code"] == 41000
    assert (
        await client.delete(f"/api/v1/files/{file_id}", headers=super_headers)
    ).status_code == 200


async def test_deleting_uploader_keeps_file_with_null_uploader(client: AsyncClient, upload_env):
    user_id = await create_test_user("uploader_user", permission_codes=("file:upload",))
    headers = auth_headers((await login(client, "uploader_user"))["access_token"])

    uploaded = await _upload(client, headers, filename="keep.txt", content=b"keep me")
    assert uploaded.status_code == 201
    file_id = uploaded.json()["data"]["id"]

    async with SessionLocal() as session:
        await session.execute(delete(User).where(User.id == user_id))
        await session.commit()

    async with SessionLocal() as session:
        record = (
            await session.execute(select(FileRecord).where(FileRecord.id == file_id))
        ).scalar_one()
        assert record.uploader_id is None

    assert [path for path in upload_env.rglob("*") if path.is_file()]
