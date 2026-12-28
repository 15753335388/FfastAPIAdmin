"""按配置创建存储后端；当前仅实现本地磁盘，后续可在此扩展对象存储。"""

from app.core.config import Settings
from app.storage.base import StorageBackend
from app.storage.local import LocalStorage


def build_storage_backend(settings: Settings) -> StorageBackend:
    """根据 STORAGE_BACKEND 返回对应实现；未知类型在启动阶段直接报错。"""
    if settings.storage_backend == "local":
        return LocalStorage(settings.upload_dir)
    raise ValueError(f"不支持的存储后端: {settings.storage_backend}")
