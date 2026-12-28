"""通用 JSON 缓存助手（cache-aside）。

Redis 未配置或不可用时：读取返回 None（调用方回源数据库）、写入与删除静默跳过，
只记录 warning，不让缓存故障影响业务请求。
"""

import asyncio
import json
import logging
from typing import Any

from app.core.config import get_settings
from app.core.redis import get_redis

logger = logging.getLogger(__name__)


async def cache_get_json(key: str) -> Any | None:
    client = get_redis()
    if client is None:
        return None
    try:
        raw = await client.get(key)
    except Exception as exc:  # noqa: BLE001 - Redis 故障统一降级
        logger.warning("Redis 读取缓存失败 key=%s：%s", key, exc)
        return None
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        logger.warning("缓存内容不是合法 JSON，按未命中处理 key=%s", key)
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int) -> bool:
    if ttl_seconds <= 0:
        return False
    client = get_redis()
    if client is None:
        return False
    try:
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        await client.set(key, payload, ex=ttl_seconds)
        return True
    except Exception as exc:  # noqa: BLE001 - Redis 故障统一降级
        logger.warning("Redis 写入缓存失败 key=%s：%s", key, exc)
        return False


async def cache_delete(*keys: str) -> None:
    valid_keys = [key for key in keys if key]
    if not valid_keys:
        return
    client = get_redis()
    if client is None:
        return
    try:
        await client.delete(*valid_keys)
    except Exception as exc:  # noqa: BLE001 - Redis 故障统一降级
        logger.warning("Redis 删除缓存失败 key=%s：%s", ",".join(valid_keys), exc)


_pending_delete_tasks: set[asyncio.Task] = set()


async def _delayed_delete(keys: tuple[str, ...], delay: float) -> None:
    try:
        await asyncio.sleep(delay)
    except asyncio.CancelledError:
        return
    await cache_delete(*keys)


async def cache_delete_twice(*keys: str, delay: float | None = None) -> None:
    """延迟双删：提交后立即删除，再延迟删除一次，缓解并发读回填旧值的竞态。"""
    valid_keys = [key for key in keys if key]
    if not valid_keys:
        return
    await cache_delete(*valid_keys)
    if get_redis() is None:
        return
    wait = get_settings().cache_double_delete_delay_seconds if delay is None else delay
    if wait <= 0:
        return
    try:
        task = asyncio.create_task(_delayed_delete(tuple(valid_keys), wait))
    except RuntimeError:
        return
    _pending_delete_tasks.add(task)
    task.add_done_callback(_pending_delete_tasks.discard)
