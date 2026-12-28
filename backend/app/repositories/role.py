"""角色数据访问：查询角色时一并加载权限集合，并辅助判断角色是否仍被用户使用。"""

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.models.role import Role
from app.models.user import sys_user_roles
from app.repositories.base import BaseRepository


class RoleRepository(BaseRepository[Role]):
    model = Role

    async def get_by_id(self, role_id: int) -> Role | None:
        """读取角色及权限；强制刷新，确保同一会话内刚更新的授权关系可立即回读。"""
        stmt = (
            select(Role)
            .where(Role.id == role_id)
            .options(selectinload(Role.permissions))
            # 同一会话内更新权限后重新查询时，避免返回身份映射中的旧集合
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_ids(self, role_ids: list[int]) -> list[Role]:
        """按 ID 批量读取角色及其权限；调用方通过数量判断是否有无效 ID。"""
        if not role_ids:
            return []
        stmt = (
            select(Role)
            .where(Role.id.in_(role_ids))
            .options(selectinload(Role.permissions))
            .order_by(Role.id)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_by_codes(self, codes: list[str]) -> list[Role]:
        """按角色编码批量读取角色及其权限，供导入等按编码引用的场景使用。"""
        if not codes:
            return []
        stmt = (
            select(Role)
            .where(Role.code.in_(codes))
            .options(selectinload(Role.permissions))
            .order_by(Role.id)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list(
        self, *, page: int, page_size: int, keyword: str | None = None
    ) -> tuple[list[Role], int]:
        """分页查询角色；keyword 同时匹配角色名称和编码。"""
        conditions = []
        if keyword:
            conditions.append(
                Role.name.contains(keyword, autoescape=True)
                | Role.code.contains(keyword, autoescape=True)
            )

        total_stmt = select(func.count(Role.id)).where(*conditions)
        total = (await self.session.execute(total_stmt)).scalar_one()

        stmt = (
            select(Role)
            .where(*conditions)
            .options(selectinload(Role.permissions))
            .order_by(Role.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def name_exists(self, name: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(Role.id)).where(Role.name == name)
        if exclude_id is not None:
            stmt = stmt.where(Role.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def code_exists(self, code: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(Role.id)).where(Role.code == code)
        if exclude_id is not None:
            stmt = stmt.where(Role.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def count_users(self, role_id: int) -> int:
        """统计直接绑定该角色的用户数，用于删除前的占用检查。"""
        stmt = (
            select(func.count())
            .select_from(sys_user_roles)
            .where(sys_user_roles.c.role_id == role_id)
        )
        return (await self.session.execute(stmt)).scalar_one()

    async def delete(self, role: Role) -> None:
        # 角色-权限关联由数据库 ON DELETE CASCADE 清理，避免 ORM 重复删除关联行
        await self.session.execute(delete(Role).where(Role.id == role.id))
