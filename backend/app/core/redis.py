"""Redis 异步客户端生命周期与降级处理。

- `get_redis()` 按配置懒创建模块级客户端，未配置 `REDIS_URL` 返回 None；
- Redis 操作失败时由调用方（缓存/锁/认证存储）捕获并降级，本模块只提供连接；
- 事件循环变化（测试或热重载）时自动重建客户端，避免连接池跨循环复用。
"""

import asyncio
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_client: Redis | None = None
_client_loop: asyncio.AbstractEventLoop | None = None


def _build_client(url: str) -> Redis:
    settings = get_settings()
    return Redis.from_url(
        url,
        encoding="utf-8",
        decode_responses=True,
        protocol=2,
        socket_timeout=settings.redis_socket_timeout,
        socket_connect_timeout=settings.redis_socket_timeout,
        max_connections=settings.redis_max_connections,
        health_check_interval=30,
    )


def get_redis() -> Redis | None:
    """返回 Redis 客户端；未配置或连接串无效时返回 None（调用方走降级路径）。"""
    global _client, _client_loop

    settings = get_settings()
    url = settings.redis_url_value
    if not url:
        return None

    try:
        loop: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if _client is not None and loop is not None and _client_loop is not None:
        if _client_loop is not loop:
            # 旧事件循环已结束，连接池不能再复用，直接重建客户端
            _client = None
            _client_loop = None

    if _client is None:
        try:
            _client = _build_client(url)
            _client_loop = loop
        except (ValueError, RedisError, OSError) as exc:
            logger.warning("初始化 Redis 客户端失败，将降级运行：%s", exc)
            _client = None
            return None
    return _client


def reset_redis() -> None:
    """丢弃当前客户端引用（测试隔离用）；不执行网络关闭，避免跨事件循环等待。"""
    global _client, _client_loop
    _client = None
    _client_loop = None


async def close_redis() -> None:
    """关闭当前 Redis 客户端连接池；应用退出时调用。"""
    global _client, _client_loop
    client = _client
    _client = None
    _client_loop = None
    if client is not None:
        try:
            await client.aclose()
        except Exception:  # noqa: BLE001 - 关闭阶段任何异常都不应阻断应用退出
            logger.debug("关闭 Redis 客户端时出现异常", exc_info=True)


async def ping_redis() -> str:
    """返回 Redis 状态：disabled（未配置）/ ok / unavailable。"""
    if get_settings().redis_url_value is None:
        return "disabled"
    client = get_redis()
    if client is None:
        return "unavailable"
    try:
        await client.ping()
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning("Redis 健康检查失败：%s", exc)
        return "unavailable"
    return "ok"


def redis_key(*parts: str) -> str:
    """按统一前缀拼接 Redis key，例如 redis_key("auth", "blacklist", jti)。"""
    prefix = get_settings().redis_key_prefix
    return prefix + ":".join(str(part) for part in parts)
