"""数据字典数据访问：字典类型与字典项查询，不提交事务。"""

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import selectinload

from app.models.dict import DictItem, DictType
from app.repositories.base import BaseRepository

_TYPE_LOAD_OPTIONS = (selectinload(DictType.items),)


class DictRepository(BaseRepository[DictType]):
    model = DictType

    async def get_type_by_id(self, type_id: int) -> DictType | None:
        """读取字典类型及其全部字典项。"""
        stmt = (
            select(DictType)
            .where(DictType.id == type_id)
            .options(*_TYPE_LOAD_OPTIONS)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_type_by_code(self, code: str) -> DictType | None:
        stmt = (
            select(DictType)
            .where(DictType.code == code)
            .options(*_TYPE_LOAD_OPTIONS)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def code_exists(self, code: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(DictType.id)).where(DictType.code == code)
        if exclude_id is not None:
            stmt = stmt.where(DictType.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def list_types(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        is_enabled: bool | None = None,
    ) -> tuple[list[DictType], int]:
        """按名称/编码关键字与启用状态分页查询字典类型。"""
        conditions = []
        if keyword:
            conditions.append(
                or_(
                    DictType.name.contains(keyword, autoescape=True),
                    DictType.code.contains(keyword, autoescape=True),
                )
            )
        if is_enabled is not None:
            conditions.append(DictType.is_enabled.is_(is_enabled))

        total = (
            await self.session.execute(select(func.count(DictType.id)).where(*conditions))
        ).scalar_one()
        stmt = (
            select(DictType)
            .where(*conditions)
            .options(*_TYPE_LOAD_OPTIONS)
            .order_by(DictType.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def delete_type_by_id(self, type_id: int) -> int:
        """删除类型并依赖外键级联清理字典项，返回受影响行数。"""
        result = await self.session.execute(delete(DictType).where(DictType.id == type_id))
        return result.rowcount or 0

    async def get_item(self, item_id: int) -> DictItem | None:
        stmt = select(DictItem).where(DictItem.id == item_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_item_in_type(self, type_id: int, item_id: int) -> DictItem | None:
        stmt = select(DictItem).where(DictItem.id == item_id, DictItem.dict_type_id == type_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def item_value_exists(
        self, type_id: int, value: str, *, exclude_id: int | None = None
    ) -> bool:
        stmt = select(func.count(DictItem.id)).where(
            DictItem.dict_type_id == type_id, DictItem.value == value
        )
        if exclude_id is not None:
            stmt = stmt.where(DictItem.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def delete_item_by_id(self, item_id: int) -> int:
        result = await self.session.execute(delete(DictItem).where(DictItem.id == item_id))
        return result.rowcount or 0
