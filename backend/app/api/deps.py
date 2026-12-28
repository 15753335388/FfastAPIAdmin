"""FastAPI 依赖项：数据库会话、当前用户、权限校验、分页参数与 service 装配。

路由通过本文件提供的 Annotated 别名声明依赖。FastAPI 在同一请求内会缓存
相同依赖的结果，因此 `CurrentUser` 与 `require_permissions` 不会重复查库。
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.security import TokenPayload, decode_token
from app.db.session import SessionLocal
from app.models.user import User
from app.services.auth import AuthService
from app.services.captcha import CaptchaService
from app.services.config import ConfigService
from app.services.department import DepartmentService
from app.services.dict import DictService
from app.services.file import FileService
from app.services.log import LogService
from app.services.menu import MenuService
from app.services.notification import NotificationService
from app.services.ops import OpsService
from app.services.role import RoleService
from app.services.task import TaskService
from app.services.user import UserService
from app.storage.base import StorageBackend
from app.storage.factory import build_storage_backend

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


async def get_access_token_payload(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> TokenPayload:
    """解析并校验 Bearer access token，供当前用户与退出登录复用同一份载荷。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "未登录或缺少访问令牌",
            status_code=401,
            headers=_UNAUTHORIZED_HEADERS,
        )
    return decode_token(credentials.credentials, "access")


AccessTokenPayload = Annotated[TokenPayload, Depends(get_access_token_payload)]


async def get_current_user(
    payload: AccessTokenPayload,
    db: DbSession,
    request: Request,
) -> User:
    """解析 Bearer access token 并实时加载启用中的用户（含角色权限）。"""
    user = await AuthService(db).get_current_user(payload)
    if user.must_change_password:
        prefix = get_settings().api_v1_prefix.rstrip("/")
        allowed_paths = {
            f"{prefix}/auth/me",
            f"{prefix}/auth/change-password",
            f"{prefix}/auth/logout",
        }
        if request.url.path not in allowed_paths:
            raise AppError(
                ErrorCode.PASSWORD_CHANGE_REQUIRED,
                "请先修改初始或过期密码",
                status_code=403,
                data={"must_change_password": True},
            )
    # 审计中间件直接读取该快照，避免响应后再查库产生竞态
    request.state.audit_actor = (user.id, user.username)
    return user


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


# 存储后端按请求装配，测试可通过 dependency_overrides 注入临时目录
def get_storage_backend() -> StorageBackend:
    return build_storage_backend(get_settings())


StorageDep = Annotated[StorageBackend, Depends(get_storage_backend)]


def get_file_service(db: DbSession, storage: StorageDep) -> FileService:
    return FileService(db, storage, get_settings())


def get_log_service(db: DbSession) -> LogService:
    return LogService(db)


def get_captcha_service(db: DbSession) -> CaptchaService:
    return CaptchaService(db)


def get_config_service(db: DbSession) -> ConfigService:
    return ConfigService(db)


def get_dict_service(db: DbSession) -> DictService:
    return DictService(db)


def get_department_service(db: DbSession) -> DepartmentService:
    return DepartmentService(db)


def get_menu_service(db: DbSession) -> MenuService:
    return MenuService(db)


def get_task_service(db: DbSession) -> TaskService:
    return TaskService(db)


def get_notification_service(db: DbSession) -> NotificationService:
    return NotificationService(db)


def get_ops_service(db: DbSession) -> OpsService:
    return OpsService(db)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
RoleServiceDep = Annotated[RoleService, Depends(get_role_service)]
FileServiceDep = Annotated[FileService, Depends(get_file_service)]
LogServiceDep = Annotated[LogService, Depends(get_log_service)]
CaptchaServiceDep = Annotated[CaptchaService, Depends(get_captcha_service)]
ConfigServiceDep = Annotated[ConfigService, Depends(get_config_service)]
DictServiceDep = Annotated[DictService, Depends(get_dict_service)]
DepartmentServiceDep = Annotated[DepartmentService, Depends(get_department_service)]
MenuServiceDep = Annotated[MenuService, Depends(get_menu_service)]
TaskServiceDep = Annotated[TaskService, Depends(get_task_service)]
NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
OpsServiceDep = Annotated[OpsService, Depends(get_ops_service)]
