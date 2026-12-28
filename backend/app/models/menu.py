"""菜单模型：目录、菜单与按钮。

菜单树同时驱动前端动态路由与侧边栏：`menu` 节点提供路由路径与视图组件，
`dir` 仅用于分组，`button` 关联权限码供按钮级控制使用。
"""

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class Menu(TimestampMixin, Base):
    """sys_menu：菜单/目录/按钮节点。"""

    __tablename__ = "sys_menu"
    __table_args__ = (
        Index("ix_sys_menu_type", "type"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sys_menu.id"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    type: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    component: Mapped[str | None] = mapped_column(String(100), nullable=True)
    permission_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
