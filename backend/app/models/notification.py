"""站内通知模型：每个收件人一条记录，已读状态独立维护。

发送人只保存快照字段（sender_id/sender_name），不建外键；通知归属于收件人，
用户删除时由外键级联清理。
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class Notification(TimestampMixin, Base):
    """sys_notification：发给单个用户的站内通知。"""

    __tablename__ = "sys_notification"
    __table_args__ = (
        Index("ix_sys_notification_user_id", "user_id"),
        Index("ix_sys_notification_user_read", "user_id", "is_read"),
        Index("ix_sys_notification_created_at", "created_at"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sys_user.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sender_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sender_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
