"""健康检查、request_id 透传、登录/刷新以及账号停用后的令牌失效。"""

from sqlalchemy import update

from app.db.session import SessionLocal
from app.models.user import User
from tests.helpers import auth_headers, create_test_user, login


async def test_health_check_echoes_request_id(client):
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "req-health-001"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-health-001"
    body = response.json()
    assert body["code"] == 0
    assert body["data"] == {"status": "ok", "database": "ok", "redis": "ok"}
    assert body["request_id"] == "req-health-001"


async def test_login_me_refresh_and_disabled_user(client):
    user_id = await create_test_user("admin", is_superuser=True)

    bad_login = await client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "wrong-password"}
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["code"] == 40101

    tokens = await login(client, "admin")
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] > 0

    me = await client.get("/api/v1/auth/me", headers=auth_headers(tokens["access_token"]))
    assert me.status_code == 200
    assert me.json()["data"]["username"] == "admin"
    assert me.json()["data"]["is_superuser"] is True

    # refresh token 不能当作 access token 使用
    wrong_type = await client.get("/api/v1/auth/me", headers=auth_headers(tokens["refresh_token"]))
    assert wrong_type.status_code == 401
    assert wrong_type.json()["code"] == 40102

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    new_access = refreshed.json()["data"]["access_token"]
    assert (
        await client.get("/api/v1/auth/me", headers=auth_headers(new_access))
    ).status_code == 200

    async with SessionLocal() as session:
        await session.execute(update(User).where(User.id == user_id).values(is_active=False))
        await session.commit()

    # 停用后旧 access token 立即失效，refresh 也一并拒绝
    blocked = await client.get("/api/v1/auth/me", headers=auth_headers(new_access))
    assert blocked.status_code == 403
    assert blocked.json()["code"] == 40301

    blocked_refresh = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refreshed.json()["data"]["refresh_token"]}
    )
    assert blocked_refresh.status_code == 403
    assert blocked_refresh.json()["code"] == 40301
