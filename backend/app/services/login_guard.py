"""登录失败次数计数（Redis 固定窗口计数器）。

Redis 可用时按用户名与 IP 分别累加失败次数，供限流与验证码阈值判断；
Redis 未配置或读取失败时返回 None，由调用方回退到 MySQL 登录日志统计。
"""

import logging

from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis import get_redis, redis_key

logger = logging.getLogger(__name__)

# 对一组 key 原子执行 INCR，并在 key 首次创建时设置窗口过期时间
_INCR_SCRIPT = """
local max_count = 0
for i = 1, #KEYS do
  local count = redis.call('incr', KEYS[i])
  if count == 1 then
    redis.call('expire', KEYS[i], ARGV[1])
  end
  if count > max_count then
    max_count = count
  end
end
return max_count
"""


def _counter_keys(username: str, ip: str) -> list[str]:
    keys: list[str] = []
    if username:
        keys.append(redis_key("auth", "fail", "user", username))
    if ip:
        keys.append(redis_key("auth", "fail", "ip", ip))
    return keys


async def recent_failures(username: str, ip: str) -> int | None:
    """返回时间窗口内失败次数；Redis 未配置或异常返回 None 表示需回退数据库。"""
    client = get_redis()
    if client is None:
        return None
    keys = _counter_keys(username, ip)
    if not keys:
        return 0
    try:
        values = await client.mget(keys)
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning("读取登录失败计数失败，回退数据库统计：%s", exc)
        return None
    counts = [int(value) for value in values if value and str(value).isdigit()]
    return max(counts) if counts else 0


async def record_login_failure(username: str, ip: str) -> None:
    """记录一次登录失败；Redis 异常只记 debug，不影响登录流程。"""
    client = get_redis()
    if client is None:
        return
    keys = _counter_keys(username, ip)
    if not keys:
        return
    ttl_seconds = get_settings().login_rate_limit_window_minutes * 60
    try:
        await client.eval(_INCR_SCRIPT, len(keys), *keys, ttl_seconds)
    except (RedisError, OSError, TimeoutError) as exc:
        logger.debug("写入登录失败计数失败（已降级忽略）：%s", exc)
