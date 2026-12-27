"""存储后端抽象。

业务层只依赖 `StorageBackend` 的 key 读写能力，不关心文件落在本地磁盘还是
对象存储；切换实现时只需新增子类并在 factory 中注册。
"""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol


class StorageError(RuntimeError):
    """存储层读写失败；由 service 转换为统一的业务异常。"""


class StorageBackend(Protocol):
    """文件内容存储接口；key 由调用方生成，实现必须拒绝非法 key。"""

    name: str

    async def save(self, key: str, chunks: AsyncIterator[bytes]) -> None:
        """消费异步字节块并原子写入 key 对应的位置。"""
        ...

    def stream(self, key: str) -> AsyncIterator[bytes]:
        """按块读取文件内容；文件不存在时抛出 FileNotFoundError。"""
        ...

    async def delete(self, key: str) -> None:
        """删除文件；不存在时视为成功，保证幂等。"""
        ...

    async def exists(self, key: str) -> bool:
        """判断 key 对应的文件是否存在。"""
        ...

    def local_path(self, key: str) -> Path | None:
        """本地存储返回可直接零拷贝发送的路径；对象存储返回 None。"""
        ...
