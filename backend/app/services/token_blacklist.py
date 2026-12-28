"""令牌黑名单读取/缓存助手。

MySQL `sys_token_blacklist` 是持久兜底与刷新令牌并发重放的唯一约束来源；
Redis 缓存 `auth:blacklist:{jti}`：`"1"` 已拉黑、`"0"` 未拉黑负缓存（短 TTL，
仅当 key 不存在时写入，避免覆盖并发写入的拉黑标记）。读取时未命中回源 MySQL，
Redis 未配置或异常时直接使用 MySQL 结果。
"""

import logging
from datetime import datetime

from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis import get_redis, redis_key
from app.repositories.auth import AuthRepository
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

_BLACKLISTED = "1"
_NOT_BLACKLISTED = "0"


def _blacklist_key(jti: str) -> str:
    return redis_key("auth", "blacklist", jti)


async def is_blacklisted(repository: AuthRepository, jti: str) -> bool:
    """判断 jti 是否在黑名单中，优先读 Redis，未命中回源 MySQL 并回填缓存。"""
    settings = get_settings()
    client = get_redis()
    cache_key = _blacklist_key(jti)
    if client is not None:
        try:
            cached = await client.get(cache_key)
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("读取令牌黑名单缓存失败，回退数据库：%s", exc)
            client = None
        else:
            if cached == _BLACKLISTED:
                return True
            if cached == _NOT_BLACKLISTED:
                return False

    entry = await repository.get_blacklist(jti)
    if entry is not None:
        if client is not None:
            remaining = int((entry.expires_at - utcnow()).total_seconds())
            if remaining > 0:
                try:
                    await client.set(cache_key, _BLACKLISTED, ex=remaining)
                except (RedisError, OSError, TimeoutError) as exc:
                    logger.warning("回填令牌黑名单缓存失败：%s", exc)
        return True

    if client is not None and settings.auth_blacklist_negative_cache_seconds > 0:
        try:
            # NX：并发 logout 已写入 "1" 时不会被负缓存覆盖
            await client.set(
                cache_key,
                _NOT_BLACKLISTED,
                nx=True,
                ex=settings.auth_blacklist_negative_cache_seconds,
            )
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("写入令牌未拉黑负缓存失败：%s", exc)
    return False


async def cache_blacklisted(jti: str, expires_at: datetime) -> None:
    """把已拉黑的 jti 写入 Redis 缓存（TTL 到令牌自然过期），失败只记日志。"""
    client = get_redis()
    if client is None:
        return
    remaining = int((expires_at - utcnow()).total_seconds())
    if remaining <= 0:
        return
    try:
        await client.set(_blacklist_key(jti), _BLACKLISTED, ex=remaining)
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning("写入令牌黑名单缓存失败：%s", exc)
