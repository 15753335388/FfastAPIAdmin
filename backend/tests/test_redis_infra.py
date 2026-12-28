"""Redis 缓存、分布式锁、认证状态迁移与降级回退测试。"""

import hashlib
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import update

from app.core import cache
from app.core import lock as lock_module
from app.core.redis import get_redis, redis_key
from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.auth import Captcha
from app.models.config import SystemConfig
from app.models.dict import DictItem
from app.models.log import LoginLog
from app.models.task import Task, TaskStatus
from app.services import captcha as captcha_module
from app.services import login_guard, token_blacklist
from app.services.captcha import CaptchaService
from app.utils.time import utcnow
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    return auth_headers((await login(client, "root"))["access_token"])


async def test_cache_json_roundtrip_ttl_and_delete():
    client = get_redis()
    assert client is not None
    key = redis_key("test", "cache", "roundtrip")

    assert await cache.cache_get_json(key) is None
    assert await cache.cache_set_json(key, {"a": 1, "中文": "值"}, 30) is True
    assert await cache.cache_get_json(key) == {"a": 1, "中文": "值"}
    ttl = await client.ttl(key)
    assert 0 < ttl <= 30

    await cache.cache_delete(key)
    assert await cache.cache_get_json(key) is None
    # 非法 JSON 按未命中处理
    await client.set(key, "not-json", ex=30)
    assert await cache.cache_get_json(key) is None


async def test_cache_and_lock_degrade_without_redis(monkeypatch):
    monkeypatch.setattr(cache, "get_redis", lambda: None)
    monkeypatch.setattr(lock_module, "get_redis", lambda: None)
    monkeypatch.setattr(login_guard, "get_redis", lambda: None)

    assert await cache.cache_get_json("x") is None
    assert await cache.cache_set_json("x", {"a": 1}, 30) is False
    await cache.cache_delete("x")

    async with lock_module.distributed_lock("test:lock:disabled") as acquired:
        assert acquired is True

    assert await login_guard.recent_failures("u", "1.2.3.4") is None


async def test_distributed_lock_mutual_exclusion_and_release():
    client = get_redis()
    assert client is not None
    key = redis_key("lock", "test:lock:exclusive")

    async with lock_module.distributed_lock("test:lock:exclusive", ttl_seconds=5) as acquired:
        assert acquired is True
        assert await client.get(key) is not None

        async with lock_module.distributed_lock("test:lock:exclusive", ttl_seconds=5) as second:
            assert second is False

        async with lock_module.distributed_lock(
            "test:lock:exclusive", ttl_seconds=5, wait_timeout=0.25, retry_interval=0.05
        ) as waited:
            assert waited is False

    assert await client.get(key) is None
    async with lock_module.distributed_lock("test:lock:exclusive", ttl_seconds=5) as again:
        assert again is True


async def test_distributed_lock_keeps_foreign_token():
    client = get_redis()
    assert client is not None
    key = redis_key("lock", "test:lock:foreign")

    async with lock_module.distributed_lock("test:lock:foreign", ttl_seconds=5):
        # 模拟锁过期后被其他持有者重新获取
        await client.set(key, "someone-else", ex=30)

    assert await client.get(key) == "someone-else"


async def test_health_reports_redis_status(client, monkeypatch):
    ok = await client.get("/api/v1/health")
    assert ok.json()["data"]["redis"] == "ok"

    async def fake_unavailable() -> str:
        return "unavailable"

    monkeypatch.setattr("app.api.v1.health.ping_redis", fake_unavailable)
    degraded = await client.get("/api/v1/health")
    assert degraded.status_code == 200
    assert degraded.json()["data"]["redis"] == "unavailable"

    async def fake_disabled() -> str:
        return "disabled"

    monkeypatch.setattr("app.api.v1.health.ping_redis", fake_disabled)
    disabled = await client.get("/api/v1/health")
    assert disabled.status_code == 200
    assert disabled.json()["data"]["redis"] == "disabled"


async def test_blacklist_uses_redis_and_falls_back_to_mysql(client, monkeypatch):
    await create_test_user("redis_user")
    tokens = await login(client, "redis_user")
    headers = auth_headers(tokens["access_token"])
    jti = decode_token(tokens["access_token"], "access").jti
    cache_key = redis_key("auth", "blacklist", jti)

    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 200
    redis_client = get_redis()
    assert redis_client is not None
    assert await redis_client.get(cache_key) == "0"

    logout = await client.post(
        "/api/v1/auth/logout",
        headers=headers,
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout.status_code == 200
    assert await redis_client.get(cache_key) == "1"
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401

    # Redis 不可用时回退 MySQL 黑名单
    monkeypatch.setattr(token_blacklist, "get_redis", lambda: None)
    await create_test_user("fallback_user")
    fallback_tokens = await login(client, "fallback_user")
    fallback_headers = auth_headers(fallback_tokens["access_token"])
    logout2 = await client.post(
        "/api/v1/auth/logout",
        headers=fallback_headers,
        json={"refresh_token": fallback_tokens["refresh_token"]},
    )
    assert logout2.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=fallback_headers)).status_code == 401


async def test_login_rate_limit_uses_redis_and_db_fallback(client, monkeypatch):
    await create_test_user("rate_redis_user")
    # 连续错误登录写入 Redis 计数器
    for _ in range(2):
        failed = await client.post(
            "/api/v1/auth/login",
            json={"username": "rate_redis_user", "password": "WrongPass123!"},
            headers={"X-Forwarded-For": "10.1.1.1"},
        )
        assert failed.status_code == 401
    redis_client = get_redis()
    assert redis_client is not None
    user_count = int(await redis_client.get(redis_key("auth", "fail", "user", "rate_redis_user")))
    ip_count = int(await redis_client.get(redis_key("auth", "fail", "ip", "10.1.1.1")))
    assert user_count >= 2 and ip_count >= 2

    # 直接预置到限流阈值后返回 429
    for _ in range(30):
        await login_guard.record_login_failure("limited_redis_user", "10.2.2.2")
    limited = await client.post(
        "/api/v1/auth/login",
        json={"username": "limited_redis_user", "password": "Password123!"},
        headers={"X-Forwarded-For": "10.2.2.2"},
    )
    assert limited.status_code == 429

    # Redis 不可用时回退 MySQL 登录日志统计
    monkeypatch.setattr(login_guard, "get_redis", lambda: None)
    async with SessionLocal() as session:
        session.add_all(
            LoginLog(
                username="limited_db_user",
                success=False,
                reason="密码错误",
                ip="10.3.3.3",
                user_agent="test",
                request_id=f"fallback-{index}",
            )
            for index in range(30)
        )
        await session.commit()
    limited_db = await client.post(
        "/api/v1/auth/login",
        json={"username": "limited_db_user", "password": "Password123!"},
        headers={"X-Forwarded-For": "10.3.3.3"},
    )
    assert limited_db.status_code == 429


async def test_captcha_redis_store_and_db_fallback(monkeypatch):
    redis_client = get_redis()
    assert redis_client is not None
    code_hash = hashlib.sha256(b"abcd").hexdigest()
    captcha_id = uuid4().hex
    await redis_client.set(redis_key("auth", "captcha", captcha_id), code_hash, ex=60)

    async with SessionLocal() as session:
        service = CaptchaService(session)
        assert await service.verify(captcha_id, "ABCD") is True
        # 一次性：再次校验失败
        assert await service.verify(captcha_id, "ABCD") is False
    assert await redis_client.get(redis_key("auth", "captcha", captcha_id)) is None

    # Redis 无该 key 时回退 MySQL 记录（兼容降级期间写入的验证码）
    db_captcha_id = uuid4().hex
    async with SessionLocal() as session:
        session.add(
            Captcha(
                id=db_captcha_id,
                code_hash=code_hash,
                expires_at=utcnow() + timedelta(minutes=5),
            )
        )
        await session.commit()
        service = CaptchaService(session)
        assert await service.verify(db_captcha_id, "ABCD") is True

    # Redis 不可用时 create 落库
    monkeypatch.setattr(captcha_module, "get_redis", lambda: None)
    async with SessionLocal() as session:
        service = CaptchaService(session)
        created = await service.create()
        record = await session.get(Captcha, created.captcha_id)
        assert record is not None


async def test_config_public_cache_and_invalidation(client):
    headers = await _super_headers(client)
    created = await client.post(
        "/api/v1/configs",
        headers=headers,
        json={
            "key": "site.cache_test",
            "name": "缓存测试",
            "value": "v1",
            "value_type": "string",
            "is_public": True,
        },
    )
    assert created.status_code == 201, created.text
    config_id = created.json()["data"]["id"]

    public = await client.get("/api/v1/configs/public", headers=headers)
    assert public.json()["data"]["site.cache_test"] == "v1"
    redis_client = get_redis()
    assert redis_client is not None
    cache_key = redis_key("cache", "config", "public")
    assert await redis_client.get(cache_key) is not None

    # 直接改数据库：命中缓存仍返回旧值
    async with SessionLocal() as session:
        await session.execute(
            update(SystemConfig).where(SystemConfig.id == config_id).values(value="v2")
        )
        await session.commit()
    cached = await client.get("/api/v1/configs/public", headers=headers)
    assert cached.json()["data"]["site.cache_test"] == "v1"

    # 通过接口更新：缓存失效并返回新值
    updated = await client.patch(
        f"/api/v1/configs/{config_id}", headers=headers, json={"value": "v3"}
    )
    assert updated.status_code == 200, updated.text
    fresh = await client.get("/api/v1/configs/public", headers=headers)
    assert fresh.json()["data"]["site.cache_test"] == "v3"


async def test_dict_code_cache_and_invalidation(client):
    headers = await _super_headers(client)
    created_type = await client.post(
        "/api/v1/dicts",
        headers=headers,
        json={"name": "缓存状态", "code": "cache_status"},
    )
    assert created_type.status_code == 201, created_type.text
    type_id = created_type.json()["data"]["id"]

    enabled = await client.post(
        f"/api/v1/dicts/{type_id}/items",
        headers=headers,
        json={"label": "启用", "value": "1", "sort": 1},
    )
    disabled = await client.post(
        f"/api/v1/dicts/{type_id}/items",
        headers=headers,
        json={"label": "停用", "value": "0", "sort": 2, "is_enabled": False},
    )
    assert enabled.status_code == 201 and disabled.status_code == 201
    item_id = enabled.json()["data"]["id"]

    first = await client.get("/api/v1/dicts/code/cache_status", headers=headers)
    assert first.status_code == 200, first.text
    assert [item["value"] for item in first.json()["data"]] == ["1"]
    redis_client = get_redis()
    assert redis_client is not None
    cache_key = redis_key("cache", "dict", "code", "cache_status")
    assert await redis_client.get(cache_key) is not None

    # 直接改数据库：命中缓存仍返回旧标签
    async with SessionLocal() as session:
        await session.execute(update(DictItem).where(DictItem.id == item_id).values(label="已修改"))
        await session.commit()
    cached = await client.get("/api/v1/dicts/code/cache_status", headers=headers)
    assert cached.json()["data"][0]["label"] == "启用"

    # 通过接口修改字典项：缓存失效
    updated = await client.patch(
        f"/api/v1/dicts/{type_id}/items/{item_id}",
        headers=headers,
        json={"label": "新标签"},
    )
    assert updated.status_code == 200, updated.text
    fresh = await client.get("/api/v1/dicts/code/cache_status", headers=headers)
    assert fresh.json()["data"][0]["label"] == "新标签"

    # 停用字典类型后缓存失效，读取返回 404
    disabled_type = await client.patch(
        f"/api/v1/dicts/{type_id}", headers=headers, json={"is_enabled": False}
    )
    assert disabled_type.status_code == 200, disabled_type.text
    gone = await client.get("/api/v1/dicts/code/cache_status", headers=headers)
    assert gone.status_code == 404


async def test_task_retry_returns_conflict_when_locked(client):
    headers = await _super_headers(client)
    async with SessionLocal() as session:
        task = Task(
            task_type="test.flaky",
            status=TaskStatus.FAILED,
            payload="{}",
            attempts=1,
            max_attempts=3,
            created_by_username="root",
        )
        session.add(task)
        await session.commit()
        task_id = task.id

    redis_client = get_redis()
    assert redis_client is not None
    lock_key = redis_key("lock", f"task:retry:{task_id}")
    await redis_client.set(lock_key, "other-holder", ex=30)

    conflict = await client.post(f"/api/v1/tasks/{task_id}/retry", headers=headers)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == 40900


async def test_cache_delete_twice_removes_concurrent_refill():
    import asyncio

    client = get_redis()
    assert client is not None
    key = redis_key("test", "cache", "double-delete")
    await client.set(key, "old", ex=60)

    await cache.cache_delete_twice(key, delay=0.05)
    assert await client.get(key) is None
    # 模拟并发读把旧值重新回填
    await client.set(key, "stale-refill", ex=60)
    await asyncio.sleep(0.15)
    assert await client.get(key) is None


async def test_blacklist_fail_closed_when_db_commit_fails(client, monkeypatch):
    from app.core.exceptions import AppError, ErrorCode

    await create_test_user("failclosed_user")
    tokens = await login(client, "failclosed_user")
    headers = auth_headers(tokens["access_token"])
    jti = decode_token(tokens["access_token"], "access").jti

    async def failing_commit(*_args, **_kwargs):
        raise AppError(ErrorCode.INTERNAL_ERROR, "模拟数据库提交失败", status_code=500)

    monkeypatch.setattr("app.services.auth.commit_or_conflict", failing_commit)
    response = await client.post("/api/v1/auth/logout", headers=headers, json={})
    assert response.status_code == 500

    # Redis 已在数据库提交前写入黑名单：数据库失败时令牌仍然失效（fail closed）
    redis_client = get_redis()
    assert redis_client is not None
    assert await redis_client.get(redis_key("auth", "blacklist", jti)) == "1"
    denied = await client.get("/api/v1/auth/me", headers=headers)
    assert denied.status_code == 401
