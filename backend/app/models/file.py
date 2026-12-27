"""文件元数据模型。

只记录文件的展示信息与存储定位（storage_backend + storage_key），物理内容由
`app/storage` 负责；不建 ORM 关系，上传者删除后由外键把 uploader_id 置空。
"""

from sqlalchemy import BigInteger, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class FileRecord(TimestampMixin, Base):
    """sys_file：上传文件的元数据记录。"""

    __tablename__ = "sys_file"
    __table_args__ = (
        UniqueConstraint("storage_backend", "storage_key", name="uq_sys_file_storage_location"),
        Index("ix_sys_file_created_at", "created_at"),
        Index("ix_sys_file_content_type", "content_type"),
        Index("ix_sys_file_biz_type", "biz_type"),
        Index("ix_sys_file_uploader_id", "uploader_id"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(128), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(20), nullable=False, default="local")
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(127), nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploader_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sys_user.id", ondelete="SET NULL"),
        nullable=True,
    )
    biz_type: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
