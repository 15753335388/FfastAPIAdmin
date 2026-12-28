"""基于 Redis 的分布式锁。

用 `SET key token NX PX ttl` 互斥获取，释放时通过 Lua 校验 token 再删除，
避免误删其他持有者重新获取的锁。Redis 未配置或操作失败时降级为无锁（yield True），
调用方仍需依赖数据库约束保证最终一致性。
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.exceptions import RedisError

from app.core.redis import get_redis
from app.core.redis import redis_key as build_redis_key

logger = logging.getLogger(__name__)

_RELEASE_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""


@asynccontextmanager
async def distributed_lock(
    key: str,
    *,
    ttl_seconds: int = 30,
    wait_timeout: float = 0.0,
    retry_interval: float = 0.1,
) -> AsyncIterator[bool]:
    """尝试获取分布式锁并 yield 是否获取成功；退出作用域时自动释放。"""
    client = get_redis()
    if client is None:
        yield True
        return

    full_key = build_redis_key("lock", key)
    token = uuid.uuid4().hex
    ttl_ms = max(1000, int(ttl_seconds * 1000))
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(0.0, wait_timeout)
    acquired = False
    try:
        while True:
            if await client.set(full_key, token, nx=True, px=ttl_ms):
                acquired = True
                break
            if loop.time() >= deadline:
                break
            await asyncio.sleep(retry_interval)
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning("获取分布式锁失败，降级为无锁 key=%s：%s", key, exc)
        yield True
        return

    if not acquired:
        yield False
        return

    try:
        yield True
    finally:
        try:
            await client.eval(_RELEASE_SCRIPT, 1, full_key, token)
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("释放分布式锁失败 key=%s：%s", key, exc)
