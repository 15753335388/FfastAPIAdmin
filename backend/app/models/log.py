"""审计日志模型：操作日志与登录日志。

日志是追加型审计数据，user_id 与 username 都作为不可变快照保存，不建外键，
避免用户删除/改名后历史记录丢失或写入时因外键约束失败。
"""

from sqlalchemy import BigInteger, Boolean, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class OperationLog(TimestampMixin, Base):
    """sys_operation_log：一次写操作的请求摘要与结果。"""

    __tablename__ = "sys_operation_log"
    __table_args__ = (
        Index("ix_sys_operation_log_created_at", "created_at"),
        Index("ix_sys_operation_log_user_id", "user_id"),
        Index("ix_sys_operation_log_success", "success"),
        Index("ix_sys_operation_log_method", "method"),
        Index("ix_sys_operation_log_request_id", "request_id"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    username: Mapped[str | None] = mapped_column(String(50), nullable=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource: Mapped[str] = mapped_column(String(50), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    ip: Mapped[str] = mapped_column(String(45), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    summary: Mapped[str] = mapped_column(String(500), nullable=False, default="")


class LoginLog(TimestampMixin, Base):
    """sys_login_log：登录成功/失败记录及原因。"""

    __tablename__ = "sys_login_log"
    __table_args__ = (
        Index("ix_sys_login_log_created_at", "created_at"),
        Index("ix_sys_login_log_user_id", "user_id"),
        Index("ix_sys_login_log_username", "username"),
        Index("ix_sys_login_log_success", "success"),
        Index("ix_sys_login_log_request_id", "request_id"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    ip: Mapped[str] = mapped_column(String(45), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
