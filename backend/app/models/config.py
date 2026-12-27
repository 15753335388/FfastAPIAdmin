"""系统配置模型。

配置以键值形式保存，value 统一存字符串并通过 value_type 描述语义；
内置配置由种子脚本写入，允许修改值但禁止删除。
"""

from sqlalchemy import BigInteger, Boolean, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class SystemConfig(TimestampMixin, Base):
    """sys_config：系统参数配置。"""

    __tablename__ = "sys_config"
    __table_args__ = (
        Index("ix_sys_config_group_name", "group_name"),
        Index("ix_sys_config_is_public", "is_public"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    value_type: Mapped[str] = mapped_column(String(20), nullable=False, default="string")
    group_name: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
