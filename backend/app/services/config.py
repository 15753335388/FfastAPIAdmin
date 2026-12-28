"""系统配置业务规则：键唯一、按类型校验取值、内置配置删除保护。"""

import json
import math

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_delete_twice, cache_get_json, cache_set_json
from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.redis import redis_key
from app.models.config import SystemConfig
from app.repositories.config import ConfigRepository
from app.schemas.config import ConfigCreate, ConfigUpdate
from app.services.common import commit_or_conflict

_PUBLIC_CACHE_KEY = redis_key("cache", "config", "public")


class ConfigService:
    """系统配置服务；写方法自行提交事务。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.configs = ConfigRepository(session)

    @staticmethod
    def _normalize_value(value_type: str, value: str) -> str:
        """按 value_type 校验并规范化取值，失败抛出 400 业务异常。"""
        if value_type == "string":
            return value
        if value_type == "number":
            stripped = value.strip()
            try:
                number = float(stripped)
            except ValueError as exc:
                raise AppError(ErrorCode.BAD_REQUEST, "配置值必须是数字", status_code=400) from exc
            if not math.isfinite(number):
                raise AppError(ErrorCode.BAD_REQUEST, "配置值必须是有限数字", status_code=400)
            return stripped
        if value_type == "boolean":
            lowered = value.strip().lower()
            if lowered not in {"true", "false"}:
                raise AppError(ErrorCode.BAD_REQUEST, "配置值必须是 true 或 false", status_code=400)
            return lowered
        if value_type == "json":
            try:
                json.loads(value)
            except json.JSONDecodeError as exc:
                raise AppError(
                    ErrorCode.BAD_REQUEST, "配置值必须是合法的 JSON", status_code=400
                ) from exc
            return value
        raise AppError(ErrorCode.BAD_REQUEST, "不支持的配置值类型", status_code=400)

    async def list_configs(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        group_name: str | None = None,
    ) -> tuple[list[SystemConfig], int]:
        return await self.configs.list_configs(
            page=page, page_size=page_size, keyword=keyword, group_name=group_name
        )

    async def get_config(self, config_id: int) -> SystemConfig:
        config = await self.configs.get_by_id(config_id)
        if config is None:
            raise AppError(ErrorCode.NOT_FOUND, "配置不存在", status_code=404)
        return config

    async def create_config(self, payload: ConfigCreate) -> SystemConfig:
        if await self.configs.key_exists(payload.key):
            raise AppError(ErrorCode.CONFLICT, "配置键已存在", status_code=409)
        value = self._normalize_value(payload.value_type, payload.value)
        config = SystemConfig(
            key=payload.key,
            name=payload.name,
            value=value,
            value_type=payload.value_type,
            group_name=payload.group_name,
            description=payload.description,
            is_builtin=False,
            is_public=payload.is_public,
        )
        await self.configs.add(config)
        await commit_or_conflict(self.session, "配置键已存在")
        await cache_delete_twice(_PUBLIC_CACHE_KEY)
        return await self.get_config(config.id)

    async def update_config(self, config_id: int, payload: ConfigUpdate) -> SystemConfig:
        target = await self.get_config(config_id)
        data = payload.model_dump(exclude_unset=True)
        if "value_type" in data or "value" in data:
            value_type = data.get("value_type", target.value_type)
            value = data.get("value", target.value)
            data["value"] = self._normalize_value(value_type, value)
        for field, value in data.items():
            setattr(target, field, value)
        await commit_or_conflict(self.session, "配置更新失败，请稍后重试")
        await cache_delete_twice(_PUBLIC_CACHE_KEY)
        return await self.get_config(target.id)

    async def delete_config(self, config_id: int) -> None:
        target = await self.get_config(config_id)
        if target.is_builtin:
            raise AppError(ErrorCode.CONFLICT, "内置配置不可删除", status_code=409)
        await self.configs.delete(target)
        await commit_or_conflict(self.session, "配置删除失败，请稍后重试")
        await cache_delete_twice(_PUBLIC_CACHE_KEY)

    async def public_configs(self) -> dict[str, str]:
        """返回所有公开配置的键值映射，正常走 Redis 缓存，写操作后立即失效。"""
        ttl = get_settings().config_cache_ttl_seconds
        if ttl > 0:
            cached = await cache_get_json(_PUBLIC_CACHE_KEY)
            if isinstance(cached, dict):
                return {str(key): str(value) for key, value in cached.items()}
        items = await self.configs.list_public()
        result = {item.key: item.value for item in items}
        if ttl > 0:
            await cache_set_json(_PUBLIC_CACHE_KEY, result, ttl)
        return result
