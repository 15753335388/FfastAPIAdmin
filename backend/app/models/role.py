"""角色模型及角色-权限关联表。

角色是权限的集合，用户通过绑定角色获得权限；`is_builtin` 标记由种子脚本维护、
不允许通过接口删除的角色。
"""

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin

# 角色与权限的多对多关联；删除角色或权限时由外键级联清理
sys_role_permissions = Table(
    "sys_role_permission",
    Base.metadata,
    Column(
        "role_id",
        BigInteger,
        ForeignKey("sys_role.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "permission_id",
        BigInteger,
        ForeignKey("sys_permission.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    **MYSQL_TABLE_KWARGS,
)


class Role(TimestampMixin, Base):
    """角色实体；编码 `code` 稳定且唯一，供程序判断，名称供展示。"""

    __tablename__ = "sys_role"
    __table_args__ = MYSQL_TABLE_KWARGS

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 行级数据权限范围：all / dept / dept_and_children / self
    data_scope: Mapped[str] = mapped_column(String(20), nullable=False, default="self")

    # 所有关系均禁止隐式懒加载，异步代码需通过 selectinload 显式指定
    permissions: Mapped[list["Permission"]] = relationship(  # noqa: F821
        secondary=sys_role_permissions,
        lazy="raise",
    )
    users: Mapped[list["User"]] = relationship(  # noqa: F821
        secondary="sys_user_role",
        back_populates="roles",
        lazy="raise",
    )
