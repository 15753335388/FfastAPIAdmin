"""文件模块请求/响应模型。

输出模型不暴露 storage_key / stored_name 等内部存储细节；previewable 由服务端
按当前内联白名单计算，避免前端重复维护一份类型规则。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.file import FileRecord


class FileOut(BaseModel):
    """文件元数据输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    content_type: str
    size: int
    sha256: str
    uploader_id: int | None
    biz_type: str
    previewable: bool = False
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: FileRecord, *, previewable: bool) -> "FileOut":
        """由 ORM 记录构造输出模型，并补充服务端计算的 previewable。"""
        out = cls.model_validate(record)
        out.previewable = previewable
        return out


class UploadOptionsOut(BaseModel):
    """上传限制说明，供前端做客户端预检和 accept 属性。"""

    max_size_bytes: int
    max_size_mb: int
    allowed_extensions: list[str]
    inline_extensions: list[str]
