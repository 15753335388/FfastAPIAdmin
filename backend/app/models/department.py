"""组织架构模型：部门树。

部门通过 parent_id 自关联成树；删除前由 service 校验是否存在下级部门或用户，
用户表的 dept_id 外键在部门删除时置空作为兜底。
"""

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class Department(TimestampMixin, Base):
    """sys_department：部门节点。"""

    __tablename__ = "sys_department"
    __table_args__ = MYSQL_TABLE_KWARGS

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sys_department.id"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    leader: Mapped[str | None] = mapped_column(String(50), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
