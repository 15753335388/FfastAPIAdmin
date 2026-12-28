"""异步任务模型：记录任务状态、负载与执行结果，供后台查询与重试。

创建人为不可变快照，不建外键（沿用审计日志约定）；任务负载以 JSON 字符串保存。
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class TaskStatus:
    """任务状态常量（数据库存字符串，避免 MySQL ENUM 变更成本）。"""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class Task(TimestampMixin, Base):
    """sys_task：一条异步任务的生命周期与执行记录。"""

    __tablename__ = "sys_task"
    __table_args__ = (
        Index("ix_sys_task_status", "status"),
        Index("ix_sys_task_task_type", "task_type"),
        Index("ix_sys_task_created_at", "created_at"),
        Index("ix_sys_task_created_by_id", "created_by_id"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=TaskStatus.PENDING)
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_by_username: Mapped[str | None] = mapped_column(String(50), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
