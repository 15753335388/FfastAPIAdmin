"""后台用户模型及用户-角色关联表。

用户与角色是多对多关系；权限不直接授予用户，而是通过“用户 → 角色 → 权限”聚合。
"""

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin

# 只保存关联关系，不承载额外业务字段；任一侧删除时由数据库级联清理
sys_user_roles = Table(
    "sys_user_role",
    Base.metadata,
    Column(
        "user_id",
        BigInteger,
        ForeignKey("sys_user.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "role_id",
        BigInteger,
        ForeignKey("sys_role.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    **MYSQL_TABLE_KWARGS,
)


class User(TimestampMixin, Base):
    """后台账号；`hashed_password` 仅保存 Argon2 哈希，不保存明文或可逆密文。"""

    __tablename__ = "sys_user"
    __table_args__ = MYSQL_TABLE_KWARGS

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # lazy="raise"：异步会话中禁止隐式懒加载，调用方必须显式 selectinload 预加载
    roles: Mapped[list["Role"]] = relationship(  # noqa: F821
        secondary=sys_user_roles,
        back_populates="users",
        lazy="raise",
    )

    @property
    def permission_codes(self) -> list[str]:
        """去重排序后的权限码集合；访问前需预加载 `roles.permissions`。"""
        return sorted({permission.code for role in self.roles for permission in role.permissions})
