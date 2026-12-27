"""本地磁盘存储实现。

写入采用“同目录临时文件 + fsync + os.replace”，避免进程中断留下半截文件；
所有磁盘操作都通过 asyncio.to_thread 交给线程池，不阻塞事件循环。
"""

import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

from app.storage.base import StorageError
from app.storage.naming import validate_storage_key

_READ_CHUNK_SIZE = 1024 * 1024


class LocalStorage:
    """把文件存放在 root 目录下，key 形如 YYYY/MM/DD/<uuid>.<ext>。"""

    name = "local"

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _resolve(self, key: str) -> Path:
        """校验 key 格式并确认最终路径位于 root 内，防止路径穿越。"""
        validate_storage_key(key)
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("非法的存储 key")
        return path

    async def save(self, key: str, chunks: AsyncIterator[bytes]) -> None:
        try:
            path = self._resolve(key)
        except ValueError as exc:
            raise StorageError(str(exc)) from exc

        temp_path = path.with_name(f".tmp-{uuid4().hex}")
        handle = None
        try:
            await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
            handle = await asyncio.to_thread(open, temp_path, "wb")
            async for chunk in chunks:
                await asyncio.to_thread(handle.write, chunk)
            await asyncio.to_thread(handle.flush)
            await asyncio.to_thread(os.fsync, handle.fileno())
            await asyncio.to_thread(handle.close)
            handle = None
            await asyncio.to_thread(os.replace, temp_path, path)
        except Exception as exc:
            if handle is not None:
                await asyncio.to_thread(handle.close)
            await asyncio.to_thread(temp_path.unlink, missing_ok=True)
            if isinstance(exc, OSError):
                raise StorageError("文件写入失败") from exc
            # 业务异常（如大小超限）由调用方处理，不能包装成存储故障
            raise

    async def stream(self, key: str) -> AsyncIterator[bytes]:
        try:
            path = self._resolve(key)
        except ValueError as exc:
            raise FileNotFoundError(key) from exc
        if not await asyncio.to_thread(path.is_file):
            raise FileNotFoundError(key)
        handle = await asyncio.to_thread(open, path, "rb")
        try:
            while True:
                chunk = await asyncio.to_thread(handle.read, _READ_CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk
        finally:
            await asyncio.to_thread(handle.close)

    async def delete(self, key: str) -> None:
        try:
            path = self._resolve(key)
        except ValueError as exc:
            raise StorageError(str(exc)) from exc
        await asyncio.to_thread(path.unlink, missing_ok=True)

    async def exists(self, key: str) -> bool:
        try:
            path = self._resolve(key)
        except ValueError:
            return False
        return await asyncio.to_thread(path.is_file)

    def local_path(self, key: str) -> Path | None:
        try:
            return self._resolve(key)
        except ValueError:
            return None
