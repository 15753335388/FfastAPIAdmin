"""数据字典业务规则：类型编码唯一、类型内字典值唯一、按编码读取启用项。"""

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_delete_twice, cache_get_json, cache_set_json
from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.redis import redis_key
from app.models.dict import DictItem, DictType
from app.repositories.dict import DictRepository
from app.schemas.dict import (
    DictItemCreate,
    DictItemOut,
    DictItemUpdate,
    DictTypeCreate,
    DictTypeUpdate,
)
from app.services.common import commit_or_conflict


def _items_cache_key(code: str) -> str:
    return redis_key("cache", "dict", "code", code)


async def _invalidate_code(code: str | None) -> None:
    if code:
        await cache_delete_twice(_items_cache_key(code))


class DictService:
    """数据字典服务；写方法自行提交事务。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.dicts = DictRepository(session)

    async def list_types(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        is_enabled: bool | None = None,
    ) -> tuple[list[DictType], int]:
        return await self.dicts.list_types(
            page=page, page_size=page_size, keyword=keyword, is_enabled=is_enabled
        )

    async def get_type(self, type_id: int) -> DictType:
        dict_type = await self.dicts.get_type_by_id(type_id)
        if dict_type is None:
            raise AppError(ErrorCode.NOT_FOUND, "字典类型不存在", status_code=404)
        return dict_type

    async def create_type(self, payload: DictTypeCreate) -> DictType:
        if await self.dicts.code_exists(payload.code):
            raise AppError(ErrorCode.CONFLICT, "字典编码已存在", status_code=409)
        dict_type = DictType(
            name=payload.name,
            code=payload.code,
            description=payload.description,
            is_enabled=payload.is_enabled,
        )
        await self.dicts.add(dict_type)
        await commit_or_conflict(self.session, "字典编码已存在")
        await _invalidate_code(dict_type.code)
        return await self.get_type(dict_type.id)

    async def update_type(self, type_id: int, payload: DictTypeUpdate) -> DictType:
        target = await self.get_type(type_id)
        old_code = target.code
        data = payload.model_dump(exclude_unset=True)
        code = data.get("code")
        if code is not None and code != target.code:
            if await self.dicts.code_exists(code, exclude_id=target.id):
                raise AppError(ErrorCode.CONFLICT, "字典编码已存在", status_code=409)
        for field, value in data.items():
            setattr(target, field, value)
        await commit_or_conflict(self.session, "字典编码已存在")
        await _invalidate_code(old_code)
        await _invalidate_code(target.code)
        return await self.get_type(target.id)

    async def delete_type(self, type_id: int) -> None:
        target = await self.get_type(type_id)
        code = target.code
        rowcount = await self.dicts.delete_type_by_id(type_id)
        if rowcount == 0:
            await self.session.rollback()
            raise AppError(ErrorCode.NOT_FOUND, "字典类型不存在", status_code=404)
        await commit_or_conflict(self.session, "字典类型删除失败，请稍后重试")
        await _invalidate_code(code)

    async def create_item(self, type_id: int, payload: DictItemCreate) -> DictItem:
        dict_type = await self.get_type(type_id)
        if await self.dicts.item_value_exists(type_id, payload.value):
            raise AppError(ErrorCode.CONFLICT, "字典值已存在", status_code=409)
        item = DictItem(
            dict_type_id=type_id,
            label=payload.label,
            value=payload.value,
            sort=payload.sort,
            is_enabled=payload.is_enabled,
            tag_type=payload.tag_type,
            description=payload.description,
        )
        await self.dicts.add(item)
        await commit_or_conflict(self.session, "字典值已存在")
        await _invalidate_code(dict_type.code)
        return await self._get_item(item.id)

    async def _get_item(self, item_id: int) -> DictItem:
        item = await self.dicts.get_item(item_id)
        if item is None:
            raise AppError(ErrorCode.NOT_FOUND, "字典项不存在", status_code=404)
        return item

    async def update_item(self, type_id: int, item_id: int, payload: DictItemUpdate) -> DictItem:
        dict_type = await self.get_type(type_id)
        target = await self.dicts.get_item_in_type(type_id, item_id)
        if target is None:
            raise AppError(ErrorCode.NOT_FOUND, "字典项不存在", status_code=404)
        data = payload.model_dump(exclude_unset=True)
        value = data.get("value")
        if value is not None and value != target.value:
            if await self.dicts.item_value_exists(type_id, value, exclude_id=target.id):
                raise AppError(ErrorCode.CONFLICT, "字典值已存在", status_code=409)
        for field, field_value in data.items():
            setattr(target, field, field_value)
        await commit_or_conflict(self.session, "字典值已存在")
        await _invalidate_code(dict_type.code)
        return await self._get_item(target.id)

    async def delete_item(self, type_id: int, item_id: int) -> None:
        dict_type = await self.get_type(type_id)
        target = await self.dicts.get_item_in_type(type_id, item_id)
        if target is None:
            raise AppError(ErrorCode.NOT_FOUND, "字典项不存在", status_code=404)
        rowcount = await self.dicts.delete_item_by_id(item_id)
        if rowcount == 0:
            await self.session.rollback()
            raise AppError(ErrorCode.NOT_FOUND, "字典项不存在", status_code=404)
        await commit_or_conflict(self.session, "字典项删除失败，请稍后重试")
        await _invalidate_code(dict_type.code)

    async def get_items_by_code(self, code: str) -> list[DictItemOut]:
        """按字典编码返回启用类型下的启用项，按 sort、id 升序；正常走 Redis 缓存。"""
        ttl = get_settings().dict_cache_ttl_seconds
        cache_key = _items_cache_key(code)
        if ttl > 0:
            cached = await cache_get_json(cache_key)
            if isinstance(cached, list):
                try:
                    return [DictItemOut.model_validate(item) for item in cached]
                except ValidationError:
                    pass
        dict_type = await self.dicts.get_type_by_code(code)
        if dict_type is None or not dict_type.is_enabled:
            raise AppError(ErrorCode.NOT_FOUND, "字典不存在或已停用", status_code=404)
        items = sorted(
            (item for item in dict_type.items if item.is_enabled),
            key=lambda item: (item.sort, item.id),
        )
        result = [DictItemOut.model_validate(item) for item in items]
        if ttl > 0:
            await cache_set_json(cache_key, [item.model_dump(mode="json") for item in result], ttl)
        return result
