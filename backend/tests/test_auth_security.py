"""认证与会话安全：登出/强制下线、刷新轮换、锁定/限流/验证码、密码策略。"""

import hashlib
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import update

from app.core.redis import get_redis, redis_key
from app.db.session import SessionLocal
from app.models.auth import Captcha
from app.models.user import User
from app.services.login_guard import record_login_failure
from app.utils.time import utcnow
from tests.helpers import DEFAULT_PASSWORD, auth_headers, create_test_user, login


def _captcha_hash(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


async def _insert_captcha(code: str = "ABCD") -> str:
    captcha_id = uuid4().hex
    async with SessionLocal() as session:
        session.add(
            Captcha(
                id=captcha_id,
                code_hash=_captcha_hash(code),
                expires_at=utcnow() + timedelta(minutes=5),
            )
        )
        await session.commit()
    return captcha_id


async def _login_with_captcha(client, username: str, password: str, *, ip: str = "10.0.0.9"):
    captcha_id = await _insert_captcha("ABCD")
    return await client.post(
        "/api/v1/auth/login",
        json={
            "username": username,
            "password": password,
            "captcha_id": captcha_id,
            "captcha_code": "abcd",
        },
        headers={"X-Forwarded-For": ip},
    )


async def test_logout_revokes_access_and_refresh(client):
    await create_test_user("logout_user")
    tokens = await login(client, "logout_user")
    headers = auth_headers(tokens["access_token"])

    response = await client.post(
        "/api/v1/auth/logout",
        headers=headers,
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert response.status_code == 200, response.text

    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 401


async def test_refresh_rotation_and_replay_detection(client):
    await create_test_user("rotate_user")
    tokens = await login(client, "rotate_user")

    rotated = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert rotated.status_code == 200, rotated.text
    new_tokens = rotated.json()["data"]
    assert new_tokens["refresh_token"] != tokens["refresh_token"]
    new_headers = auth_headers(new_tokens["access_token"])
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200

    # 旧 refresh 再次使用 -> 判定重放并让所有令牌失效
    replay = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert replay.status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 401
    new_refresh = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert new_refresh.status_code == 401

    # 重新登录恢复正常
    assert (await login(client, "rotate_user"))["access_token"]


async def test_force_logout_permission_and_effect(client):
    await create_test_user("root", is_superuser=True)
    target_id = await create_test_user("target_user")
    root_tokens = await login(client, "root")
    root_headers = auth_headers(root_tokens["access_token"])
    target_tokens = await login(client, "target_user")
    target_headers = auth_headers(target_tokens["access_token"])

    await create_test_user("weak_admin", permission_codes=("user:list",))
    weak_headers = auth_headers((await login(client, "weak_admin"))["access_token"])
    denied = await client.post(f"/api/v1/users/{target_id}/force-logout", headers=weak_headers)
    assert denied.status_code == 403
    assert (await client.post(f"/api/v1/users/{target_id}/force-logout")).status_code == 401

    forced = await client.post(f"/api/v1/users/{target_id}/force-logout", headers=root_headers)
    assert forced.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=target_headers)).status_code == 401
    assert (await login(client, "target_user"))["access_token"]


async def test_change_password_flow(client):
    await create_test_user("changer")
    tokens = await login(client, "changer")
    headers = auth_headers(tokens["access_token"])

    wrong_old = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": "WrongPass123!", "new_password": "ChangedPass789!"},
    )
    assert wrong_old.status_code == 400

    weak = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": DEFAULT_PASSWORD, "new_password": "weakpassword"},
    )
    assert weak.status_code == 422

    same = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": DEFAULT_PASSWORD, "new_password": DEFAULT_PASSWORD},
    )
    assert same.status_code == 400

    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": DEFAULT_PASSWORD, "new_password": "ChangedPass789!"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["data"] is None
    assert "重新登录" in changed.json()["message"]
    # 改密后旧令牌立即失效，必须用新密码重新登录
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "changer", "password": DEFAULT_PASSWORD},
    )
    assert old_login.status_code == 401
    new_tokens = await login(client, "changer", "ChangedPass789!")
    assert new_tokens["must_change_password"] is False
    new_headers = auth_headers(new_tokens["access_token"])
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200


async def test_first_login_and_expired_password_must_change(client):
    await create_test_user("root", is_superuser=True)
    root_headers = auth_headers((await login(client, "root"))["access_token"])

    created = await client.post(
        "/api/v1/users",
        headers=root_headers,
        json={
            "username": "new_user",
            "password": "Password123!",
            "role_ids": [],
        },
    )
    assert created.status_code == 201, created.text
    new_tokens = await login(client, "new_user")
    assert new_tokens["must_change_password"] is True
    new_headers = auth_headers(new_tokens["access_token"])
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200
    blocked = await client.get("/api/v1/users", headers=new_headers)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == 40302
    assert blocked.json()["data"]["must_change_password"] is True

    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=new_headers,
        json={"old_password": "Password123!", "new_password": "FirstLogin456!"},
    )
    assert changed.status_code == 200
    assert changed.json()["data"] is None
    # 改密后旧令牌失效，需用新密码重新登录才能继续访问
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 401
    after_tokens = await login(client, "new_user", "FirstLogin456!")
    assert after_tokens["must_change_password"] is False
    after_headers = auth_headers(after_tokens["access_token"])
    me = await client.get("/api/v1/auth/me", headers=after_headers)
    assert me.json()["data"]["must_change_password"] is False

    # 密码过期：登录时自动置为必须改密
    expired_id = await create_test_user("expired_user", permission_codes=("user:list",))
    async with SessionLocal() as session:
        await session.execute(
            update(User)
            .where(User.id == expired_id)
            .values(password_changed_at=utcnow() - timedelta(days=365))
        )
        await session.commit()
    expired_tokens = await login(client, "expired_user")
    assert expired_tokens["must_change_password"] is True
    expired_headers = auth_headers(expired_tokens["access_token"])
    denied = await client.get("/api/v1/users", headers=expired_headers)
    assert denied.status_code == 403
    assert denied.json()["code"] == 40302


async def test_lockout_and_captcha_flow(client):
    await create_test_user("locked_user")

    # 前 3 次失败累计失败次数
    for _ in range(3):
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "locked_user", "password": "WrongPass123!"},
            headers={"X-Forwarded-For": "10.0.0.9"},
        )
        assert response.status_code == 401

    # 达到阈值后缺少验证码
    no_captcha = await client.post(
        "/api/v1/auth/login",
        json={"username": "locked_user", "password": DEFAULT_PASSWORD},
        headers={"X-Forwarded-For": "10.0.0.9"},
    )
    assert no_captcha.status_code == 400
    assert no_captcha.json()["code"] == 40001
    assert no_captcha.json()["data"]["captcha_required"] is True

    # 错误验证码
    wrong_captcha = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "locked_user",
            "password": DEFAULT_PASSWORD,
            "captcha_id": await _insert_captcha("ABCD"),
            "captcha_code": "ZZZZ",
        },
        headers={"X-Forwarded-For": "10.0.0.9"},
    )
    assert wrong_captcha.status_code == 400
    assert wrong_captcha.json()["code"] == 40001

    # 验证码一次性：同一验证码第二次使用失败
    captcha_id = await _insert_captcha("ABCD")
    first_use = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "locked_user",
            "password": "WrongPass123!",
            "captcha_id": captcha_id,
            "captcha_code": "ABCD",
        },
        headers={"X-Forwarded-For": "10.0.0.9"},
    )
    assert first_use.status_code == 401
    reused = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "locked_user",
            "password": DEFAULT_PASSWORD,
            "captcha_id": captcha_id,
            "captcha_code": "ABCD",
        },
        headers={"X-Forwarded-For": "10.0.0.9"},
    )
    assert reused.status_code == 400

    # 第 5 次失败触发锁定
    locked = await _login_with_captcha(client, "locked_user", "WrongPass123!")
    assert locked.status_code == 423
    assert locked.json()["code"] == 42300

    # 锁定期间即使密码与验证码正确也拒绝
    while_locked = await _login_with_captcha(client, "locked_user", DEFAULT_PASSWORD)
    assert while_locked.status_code == 423

    # 解除锁定后可正常登录
    async with SessionLocal() as session:
        await session.execute(
            update(User)
            .where(User.username == "locked_user")
            .values(locked_until=utcnow() - timedelta(minutes=1))
        )
        await session.commit()
    assert (await _login_with_captcha(client, "locked_user", DEFAULT_PASSWORD)).status_code == 200


async def test_captcha_endpoint_and_rate_limit(client):
    response = await client.get("/api/v1/auth/captcha")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["captcha_id"] and data["expires_in"] > 0
    assert data["image"].startswith("data:image/svg+xml;base64,")
    redis_client = get_redis()
    assert redis_client is not None
    assert await redis_client.get(redis_key("auth", "captcha", data["captcha_id"])) is not None

    # 窗口内失败次数达到限流阈值（Redis 计数器）
    for _ in range(30):
        await record_login_failure("rate_limited", "10.9.9.9")
    limited = await client.post(
        "/api/v1/auth/login",
        json={"username": "rate_limited", "password": DEFAULT_PASSWORD},
        headers={"X-Forwarded-For": "10.9.9.9"},
    )
    assert limited.status_code == 429
    assert limited.json()["code"] == 42900


async def test_password_complexity_on_create(client):
    await create_test_user("root", is_superuser=True)
    headers = auth_headers((await login(client, "root"))["access_token"])

    for weak_password in ("short1!", "alllowercase", "ALLUPPERCASE123", "Password 123"):
        response = await client.post(
            "/api/v1/users",
            headers=headers,
            json={"username": "weak_pwd_user", "password": weak_password},
        )
        assert response.status_code == 422, (weak_password, response.text)
