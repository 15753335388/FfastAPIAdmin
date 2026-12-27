"""权限项查询。权限项只读，写入仅由 scripts/seed.py 完成。"""

from sqlalchemy import select

from app.models.permission import Permission
from app.repositories.base import BaseRepository


class PermissionRepository(BaseRepository[Permission]):
    model = Permission

    async def list_all(self) -> list[Permission]:
        """按主键顺序返回全部权限，保证前端权限配置列表稳定。"""
        stmt = select(Permission).order_by(Permission.id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def code_exists(self, code: str) -> bool:
        stmt = select(Permission.id).where(Permission.code == code).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    async def get_by_ids(self, permission_ids: list[int]) -> list[Permission]:
        """批量查询；调用方通过比较返回数量判断是否存在无效 ID。"""
        if not permission_ids:
            return []
        stmt = select(Permission).where(Permission.id.in_(permission_ids)).order_by(Permission.id)
        return list((await self.session.execute(stmt)).scalars().all())
