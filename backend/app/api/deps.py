"""FastAPI 依赖项：数据库会话、当前用户、权限校验、分页参数与 service 装配。

路由通过本文件提供的 Annotated 别名声明依赖。FastAPI 在同一请求内会缓存
相同依赖的结果，因此 `CurrentUser` 与 `require_permissions` 不会重复查库。
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.user import User
from app.services.auth import AuthService
from app.services.role import RoleService
from app.services.user import UserService

bearer_scheme = HTTPBearer(auto_error=False, description="Bearer access token")
_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


async def get_db() -> AsyncIterator[AsyncSession]:
    """为单个请求提供 AsyncSession。

    service 正常路径自行 commit；若请求链路抛出任何异常，这里负责回滚尚未提交的
    事务，退出 with 块时关闭会话并释放连接。
    """
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User:
    """解析 Bearer access token 并实时加载启用中的用户（含角色权限）。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "未登录或缺少访问令牌",
            status_code=401,
            headers=_UNAUTHORIZED_HEADERS,
        )
    payload = decode_token(credentials.credentials, "access")
    return await AuthService(db).get_current_user(payload.user_id)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permissions(*required_codes: str) -> Callable[..., Awaitable[None]]:
    """生成路由权限依赖：要求当前用户同时拥有全部列出的权限码。

    超级管理员直接放行；业务层还会做数据范围校验（例如不能授出自己没有的权限），
    路由依赖只回答“是否有该功能入口权限”。
    """

    async def checker(current_user: CurrentUser) -> None:
        if current_user.is_superuser:
            return
        owned_codes = set(current_user.permission_codes)
        if not set(required_codes).issubset(owned_codes):
            raise AppError(
                ErrorCode.FORBIDDEN,
                "没有执行该操作的权限",
                status_code=403,
            )

    return checker


class PageParams:
    """通用分页参数；page_size 上限 100，避免一次查询拉取过多数据。"""

    def __init__(
        self,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> None:
        self.page = page
        self.page_size = page_size


PageDep = Annotated[PageParams, Depends()]


# service 与当前请求的 session 绑定，测试时可直接覆盖 get_db 替换数据库连接
def get_auth_service(db: DbSession) -> AuthService:
    return AuthService(db)


def get_user_service(db: DbSession) -> UserService:
    return UserService(db)


def get_role_service(db: DbSession) -> RoleService:
    return RoleService(db)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
RoleServiceDep = Annotated[RoleService, Depends(get_role_service)]
