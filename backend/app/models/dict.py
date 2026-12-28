"""数据字典模型：字典类型与字典项。

一个类型下挂多个字典项，value 在同一类型内唯一；删除类型依赖数据库外键
级联清理字典项。关系均为 lazy="raise"，读取时需显式 selectinload。
"""

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class DictType(TimestampMixin, Base):
    """sys_dict_type：字典类型。"""

    __tablename__ = "sys_dict_type"
    __table_args__ = MYSQL_TABLE_KWARGS

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    items: Mapped[list["DictItem"]] = relationship(back_populates="dict_type", lazy="raise")


class DictItem(TimestampMixin, Base):
    """sys_dict_item：字典项。"""

    __tablename__ = "sys_dict_item"
    __table_args__ = (
        UniqueConstraint("dict_type_id", "value", name="uq_sys_dict_item_type_value"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    dict_type_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sys_dict_type.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[str] = mapped_column(String(100), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    tag_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    dict_type: Mapped["DictType"] = relationship(back_populates="items", lazy="raise")
