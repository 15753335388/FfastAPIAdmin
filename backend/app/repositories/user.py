"""用户数据访问。

所有返回 User 实体的查询都会同时加载“角色 → 权限”链，满足鉴权与响应序列化
对 `permission_codes` 的访问需求，避免异步场景下的隐式懒加载。
"""

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import selectinload

from app.models.role import Role
from app.models.user import User
from app.repositories.base import BaseRepository
from app.repositories.data_scope import DataScopeFilter, user_scope_conditions

_USER_LOAD_OPTIONS = (
    selectinload(User.roles).selectinload(Role.permissions),
    selectinload(User.department),
)


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_id(self, user_id: int) -> User | None:
        """读取完整用户聚合（含角色及角色权限）。"""
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(*_USER_LOAD_OPTIONS)
            # 写入后同一会话内重新读取时，强制刷新已加载的角色/权限集合
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_for_login(self, username: str) -> User | None:
        """登录只需密码哈希和启用状态，不加载角色/权限以减少一次查询。"""
        stmt = select(User).where(User.username == username)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        is_active: bool | None = None,
        scope_filter: DataScopeFilter | None = None,
    ) -> tuple[list[User], int]:
        """分页查询用户；keyword 同时匹配用户名和昵称，返回 (当前页数据, 总数)。"""
        conditions = user_scope_conditions(scope_filter)
        if keyword:
            # autoescape 让用户输入的 % 和 _ 按字面量匹配，而不是作为 LIKE 通配符
            conditions.append(
                or_(
                    User.username.contains(keyword, autoescape=True),
                    User.nickname.contains(keyword, autoescape=True),
                )
            )
        if is_active is not None:
            conditions.append(User.is_active.is_(is_active))

        total_stmt = select(func.count(User.id)).where(*conditions)
        total = (await self.session.execute(total_stmt)).scalar_one()

        stmt = (
            select(User)
            .where(*conditions)
            .options(*_USER_LOAD_OPTIONS)
            .order_by(User.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def username_exists(self, username: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(User.id)).where(User.username == username)
        if exclude_id is not None:
            stmt = stmt.where(User.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def email_exists(self, email: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(User.id)).where(User.email == email)
        if exclude_id is not None:
            stmt = stmt.where(User.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def count_active_superusers(self, *, exclude_id: int | None = None) -> int:
        """统计仍可登录的超级管理员数量，用于“至少保留一个”的约束。"""
        stmt = select(func.count(User.id)).where(
            User.is_superuser.is_(True),
            User.is_active.is_(True),
        )
        if exclude_id is not None:
            stmt = stmt.where(User.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def delete(self, user: User) -> None:
        # 用 Core DELETE 走数据库外键级联，避免 ORM 再次删除已由级联处理的关联行
        await self.session.execute(delete(User).where(User.id == user.id))
