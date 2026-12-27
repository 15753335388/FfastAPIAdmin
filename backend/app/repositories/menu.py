"""菜单数据访问：全量树查询、路径唯一性与占用统计，不提交事务。"""

from sqlalchemy import delete, func, select

from app.models.menu import Menu
from app.repositories.base import BaseRepository


class MenuRepository(BaseRepository[Menu]):
    model = Menu

    async def get_by_id(self, menu_id: int) -> Menu | None:
        stmt = select(Menu).where(Menu.id == menu_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self) -> list[Menu]:
        stmt = select(Menu).order_by(Menu.sort, Menu.id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def path_exists(self, path: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(Menu.id)).where(Menu.path == path)
        if exclude_id is not None:
            stmt = stmt.where(Menu.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def count_children(self, menu_id: int) -> int:
        stmt = select(func.count(Menu.id)).where(Menu.parent_id == menu_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def get_descendant_ids(self, menu_id: int) -> set[int]:
        """返回该菜单及其全部后代 ID，用于父级成环校验。"""
        rows = (await self.session.execute(select(Menu.id, Menu.parent_id))).all()
        children: dict[int, list[int]] = {}
        for item_id, parent_id in rows:
            if parent_id is not None:
                children.setdefault(parent_id, []).append(item_id)

        result: set[int] = set()
        stack = [menu_id]
        while stack:
            current = stack.pop()
            if current in result:
                continue
            result.add(current)
            stack.extend(children.get(current, []))
        return result

    async def delete_by_id(self, menu_id: int) -> int:
        result = await self.session.execute(delete(Menu).where(Menu.id == menu_id))
        return result.rowcount or 0
