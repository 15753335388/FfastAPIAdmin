"""权限项模型。

权限项由代码中的 PERMISSION_DEFINITIONS 定义并通过种子脚本同步，不提供
运行时增删改接口，避免权限标识被任意制造。
"""

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class Permission(TimestampMixin, Base):
    """一条后端能力标识，`code` 是鉴权时比较的唯一依据。"""

    __tablename__ = "sys_permission"
    __table_args__ = MYSQL_TABLE_KWARGS

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
