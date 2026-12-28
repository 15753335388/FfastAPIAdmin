"""组织架构数据访问：部门树查询、占用统计与 Core DELETE。"""

from sqlalchemy import delete, func, select

from app.models.department import Department
from app.models.user import User
from app.repositories.base import BaseRepository


class DepartmentRepository(BaseRepository[Department]):
    model = Department

    async def get_by_id(self, department_id: int) -> Department | None:
        stmt = select(Department).where(Department.id == department_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self) -> list[Department]:
        stmt = select(Department).order_by(Department.sort, Department.id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_enabled(self) -> list[Department]:
        stmt = (
            select(Department)
            .where(Department.is_enabled.is_(True))
            .order_by(Department.sort, Department.id)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_by_codes(self, codes: list[str]) -> list[Department]:
        """按部门编码批量读取部门，供导入等按编码引用的场景使用。"""
        if not codes:
            return []
        stmt = select(Department).where(Department.code.in_(codes)).order_by(Department.id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def code_exists(self, code: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(Department.id)).where(Department.code == code)
        if exclude_id is not None:
            stmt = stmt.where(Department.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def count_children(self, department_id: int) -> int:
        stmt = select(func.count(Department.id)).where(Department.parent_id == department_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def count_users(self, department_id: int) -> int:
        stmt = select(func.count(User.id)).where(User.dept_id == department_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def get_descendant_ids(self, department_id: int) -> set[int]:
        """返回该部门及其全部后代部门 ID；部门数量少，内存中 BFS 足够。"""
        rows = (await self.session.execute(select(Department.id, Department.parent_id))).all()
        children: dict[int, list[int]] = {}
        for dept_id, parent_id in rows:
            if parent_id is not None:
                children.setdefault(parent_id, []).append(dept_id)

        result: set[int] = set()
        stack = [department_id]
        while stack:
            current = stack.pop()
            if current in result:
                continue
            result.add(current)
            stack.extend(children.get(current, []))
        return result

    async def delete_by_id(self, department_id: int) -> int:
        result = await self.session.execute(
            delete(Department).where(Department.id == department_id)
        )
        return result.rowcount or 0
