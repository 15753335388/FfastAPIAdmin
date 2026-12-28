"""存储层与命名工具单元测试（不依赖数据库）。"""

import pytest

from app.storage.base import StorageError
from app.storage.local import LocalStorage
from app.storage.naming import (
    build_storage_key,
    content_type_for,
    extension_of,
    is_previewable,
    sanitize_original_name,
    validate_storage_key,
)


def test_naming_helpers():
    assert sanitize_original_name("../../evil.txt") == "evil.txt"
    assert sanitize_original_name("..\\evil.txt") == "evil.txt"
    assert sanitize_original_name("bad\r\nname.txt") == "badname.txt"
    assert sanitize_original_name("") == "file"
    assert sanitize_original_name("a" * 300 + ".txt").endswith(".txt")
    assert len(sanitize_original_name("a" * 300 + ".txt")) <= 255

    assert extension_of("Photo.JPG") == "jpg"
    assert extension_of("noext") == ""
    assert content_type_for("png") == "image/png"
    assert content_type_for("unknown") == "application/octet-stream"
    assert is_previewable("image/png", ["png", "pdf"]) is True
    assert is_previewable("text/plain", ["png", "pdf"]) is False

    stored_name, key = build_storage_key("txt")
    assert key.endswith(f"/{stored_name}")
    validate_storage_key(key)
    with pytest.raises(ValueError):
        validate_storage_key("../../etc/passwd")


async def test_local_storage_path_traversal_and_idempotent_delete(tmp_path):
    storage = LocalStorage(tmp_path)

    async def chunks():
        yield b"data"

    with pytest.raises(StorageError):
        await storage.save("../escape.txt", chunks())
    with pytest.raises(StorageError):
        await storage.delete("../escape.txt")
    assert await storage.exists("../escape.txt") is False
    assert storage.local_path("../escape.txt") is None

    # 删除不存在的合法 key 是幂等操作
    await storage.delete("2026/01/01/0123456789abcdef0123456789abcdef.txt")


async def test_local_storage_cleans_temp_file_on_failure(tmp_path):
    storage = LocalStorage(tmp_path)

    async def broken_chunks():
        yield b"partial"
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await storage.save("2026/01/01/0123456789abcdef0123456789abcdef.txt", broken_chunks())

    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


async def test_local_storage_round_trip(tmp_path):
    storage = LocalStorage(tmp_path)
    key = "2026/12/27/0123456789abcdef0123456789abcdef.txt"

    async def chunks():
        yield b"hello "
        yield b"world"

    await storage.save(key, chunks())
    assert await storage.exists(key) is True
    content = b"".join([chunk async for chunk in storage.stream(key)])
    assert content == b"hello world"
    assert storage.local_path(key) == (tmp_path / key).resolve()
    await storage.delete(key)
    assert await storage.exists(key) is False
