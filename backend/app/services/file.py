"""文件管理业务规则。

职责：上传时的类型/大小校验与流式落盘、元数据事务提交、下载前置校验，以及
删除时数据库记录与物理文件的一致性处理。数据库与磁盘没有共同事务，因此：
- 上传先写盘再提交数据库，提交失败清理已写文件；
- 删除先提交数据库再尽力删除物理文件，物理删除失败只记录日志。
"""

import hashlib
import logging
from collections.abc import AsyncIterator
from datetime import datetime

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, ErrorCode
from app.models.file import FileRecord
from app.models.user import User
from app.repositories.file import FileRepository
from app.schemas.file import UploadOptionsOut
from app.services.common import commit_or_conflict
from app.storage.base import StorageBackend, StorageError
from app.storage.naming import (
    build_storage_key,
    content_type_for,
    extension_of,
    is_previewable,
    sanitize_original_name,
)
from app.utils.time import to_naive_utc

logger = logging.getLogger(__name__)

_READ_CHUNK_SIZE = 1024 * 1024


class FileService:
    """文件库服务；每个写方法自行控制事务与存储清理。"""

    def __init__(self, session: AsyncSession, storage: StorageBackend, settings: Settings) -> None:
        self.session = session
        self.storage = storage
        self.settings = settings
        self.files = FileRepository(session)

    def is_previewable(self, record: FileRecord) -> bool:
        """按当前内联白名单判断文件是否允许在浏览器内预览。"""
        return is_previewable(record.content_type, self.settings.upload_inline_extensions)

    def upload_options(self) -> UploadOptionsOut:
        """返回当前上传限制，供前端预检与服务端规则保持一致。"""
        return UploadOptionsOut(
            max_size_bytes=self.settings.max_upload_bytes,
            max_size_mb=self.settings.upload_max_size_mb,
            allowed_extensions=list(self.settings.upload_allowed_extensions),
            inline_extensions=list(self.settings.upload_inline_extensions),
        )

    async def upload(
        self, upload: UploadFile, *, actor: User, biz_type: str = "general"
    ) -> FileRecord:
        """校验并保存上传文件；返回已提交的元数据记录。"""
        original_name = sanitize_original_name(upload.filename)
        ext = extension_of(original_name)
        allowed = self.settings.upload_allowed_extensions
        if not ext or ext not in allowed:
            allowed_text = ", ".join(allowed)
            raise AppError(
                ErrorCode.FILE_TYPE_NOT_ALLOWED,
                f"不支持的文件类型，仅允许：{allowed_text}",
                status_code=415,
            )

        content_type = content_type_for(ext)
        stored_name, storage_key = build_storage_key(ext)
        max_bytes = self.settings.max_upload_bytes
        hasher = hashlib.sha256()
        size = 0

        async def chunks() -> AsyncIterator[bytes]:
            nonlocal size
            while True:
                chunk = await upload.read(_READ_CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise AppError(
                        ErrorCode.FILE_TOO_LARGE,
                        f"文件大小超过限制（最大 {self.settings.upload_max_size_mb} MB）",
                        status_code=413,
                    )
                hasher.update(chunk)
                yield chunk
            if size == 0:
                raise AppError(ErrorCode.BAD_REQUEST, "文件内容为空", status_code=400)

        try:
            try:
                await self.storage.save(storage_key, chunks())
            except StorageError as exc:
                logger.exception("文件写入存储失败: key=%s", storage_key)
                raise AppError(
                    ErrorCode.FILE_STORAGE_ERROR,
                    "文件存储失败，请稍后重试",
                    status_code=507,
                ) from exc

            record = FileRecord(
                original_name=original_name,
                stored_name=stored_name,
                storage_backend=self.storage.name,
                storage_key=storage_key,
                content_type=content_type,
                size=size,
                sha256=hasher.hexdigest(),
                uploader_id=actor.id,
                biz_type=biz_type,
            )
            await self.files.add(record)
            try:
                await commit_or_conflict(self.session, "文件保存失败，请重试")
            except Exception:
                # 数据库未落库时清理物理文件，避免留下无主文件
                try:
                    await self.storage.delete(storage_key)
                except Exception:
                    logger.warning("回滚上传文件失败: key=%s", storage_key, exc_info=True)
                raise
            return record
        finally:
            await upload.close()

    async def list_files(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        content_type: str | None = None,
        biz_type: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ) -> tuple[list[FileRecord], int]:
        """返回分页文件列表与总数；权限检查由路由依赖完成。"""
        return await self.files.list(
            page=page,
            page_size=page_size,
            keyword=keyword,
            content_type=content_type,
            biz_type=biz_type,
            created_from=to_naive_utc(created_from) if created_from else None,
            created_to=to_naive_utc(created_to) if created_to else None,
        )

    async def get_file(self, file_id: int) -> FileRecord:
        """按 ID 获取文件记录，不存在时抛出 404。"""
        record = await self.files.get_by_id(file_id)
        if record is None:
            raise AppError(ErrorCode.NOT_FOUND, "文件不存在", status_code=404)
        return record

    async def prepare_download(self, file_id: int, *, inline: bool) -> FileRecord:
        """下载/预览前置校验：存在、允许内联、物理内容仍在。"""
        record = await self.get_file(file_id)
        if inline and not self.is_previewable(record):
            raise AppError(ErrorCode.BAD_REQUEST, "该文件类型不支持在线预览", status_code=400)
        if not await self.storage.exists(record.storage_key):
            raise AppError(ErrorCode.FILE_CONTENT_MISSING, "文件内容已丢失", status_code=410)
        return record

    def local_path(self, record: FileRecord):
        """本地存储时返回可零拷贝发送的路径，对象存储返回 None。"""
        return self.storage.local_path(record.storage_key)

    def iter_content(self, record: FileRecord) -> AsyncIterator[bytes]:
        """返回存储层的字节块迭代器，供非本地存储的流式响应使用。"""
        return self.storage.stream(record.storage_key)

    async def delete_file(self, file_id: int) -> None:
        """删除文件记录并尽力清理物理文件；并发删除时后到请求返回 404。"""
        record = await self.get_file(file_id)
        rowcount = await self.files.delete_by_id(file_id)
        if rowcount == 0:
            await self.session.rollback()
            raise AppError(ErrorCode.NOT_FOUND, "文件不存在", status_code=404)
        await commit_or_conflict(self.session, "文件删除失败，请稍后重试")
        try:
            await self.storage.delete(record.storage_key)
        except Exception:
            logger.warning(
                "文件记录已删除但物理文件清理失败，需后续巡检: key=%s",
                record.storage_key,
                exc_info=True,
            )
