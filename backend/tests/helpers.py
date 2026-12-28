"""测试数据构造与常用请求辅助；只应作用于 conftest 已切换好的测试库。"""

from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User

DEFAULT_PASSWORD = "Password123!"


async def create_test_user(
    username: str,
    *,
    password: str = DEFAULT_PASSWORD,
    permission_codes: tuple[str, ...] = (),
    is_superuser: bool = False,
    is_active: bool = True,
    data_scope: str = "all",
    dept_id: int | None = None,
    email: str | None = None,
) -> int:
    """直接通过 ORM 造一个用户，并把指定权限码打包成角色绑定；返回用户 ID。"""
    async with SessionLocal() as session:
        permissions: list[Permission] = []
        for code in permission_codes:
            permission = (
                await session.execute(select(Permission).where(Permission.code == code))
            ).scalar_one_or_none()
            if permission is None:
                permission = Permission(code=code, name=code, description=None)
                session.add(permission)
                await session.flush()
            permissions.append(permission)

        user = User(
            username=username,
            hashed_password=hash_password(password),
            is_active=is_active,
            is_superuser=is_superuser,
            dept_id=dept_id,
            email=email,
        )
        if permissions:
            user.roles = [
                Role(
                    name=f"role-{username}",
                    code=f"role_{username.lower()}",
                    is_builtin=False,
                    data_scope=data_scope,
                    permissions=permissions,
                )
            ]
        session.add(user)
        await session.commit()
        return user.id


async def login(client: AsyncClient, username: str, password: str = DEFAULT_PASSWORD) -> dict:
    """登录并断言成功，返回响应 data（令牌对）。"""
    response = await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def auth_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}
