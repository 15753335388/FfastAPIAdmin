"""用户管理路由。

每个接口通过 `require_permissions` 声明所需的操作权限，并把操作者传给 service
做数据级校验；本层不写业务规则，也不直接操作数据库。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import (
    CurrentUser,
    PageDep,
    UserServiceDep,
    require_permissions,
)
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.user import UserCreate, UserOut, UserResetPassword, UserUpdate

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("", response_model=ApiResponse[PageResult[UserOut]], summary="用户列表")
async def list_users(
    request: Request,
    actor: CurrentUser,
    service: UserServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.USER_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
) -> ApiResponse[PageResult[UserOut]]:
    items, total = await service.list_users(
        actor=actor,
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        is_active=is_active,
    )
    page_data = PageResult[UserOut](
        items=[UserOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(page_data, request)


@router.get("/{user_id}", response_model=ApiResponse[UserOut], summary="用户详情")
async def get_user(
    request: Request,
    user_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: UserServiceDep,
    _: None = Depends(require_permissions(Perm.USER_READ)),
) -> ApiResponse[UserOut]:
    user = await service.get_user_for_actor(user_id, actor)
    return success(UserOut.model_validate(user), request)


@router.post(
    "",
    response_model=ApiResponse[UserOut],
    status_code=201,
    summary="创建用户",
)
async def create_user(
    request: Request,
    payload: UserCreate,
    actor: CurrentUser,
    service: UserServiceDep,
    _: None = Depends(require_permissions(Perm.USER_CREATE)),
) -> ApiResponse[UserOut]:
    user = await service.create_user(payload, actor)
    return success(UserOut.model_validate(user), request, message="created")


@router.patch("/{user_id}", response_model=ApiResponse[UserOut], summary="编辑用户")
async def update_user(
    request: Request,
    user_id: Annotated[int, Path(ge=1)],
    payload: UserUpdate,
    actor: CurrentUser,
    service: UserServiceDep,
    _: None = Depends(require_permissions(Perm.USER_UPDATE)),
) -> ApiResponse[UserOut]:
    user = await service.update_user(user_id, payload, actor)
    return success(UserOut.model_validate(user), request, message="updated")


@router.post(
    "/{user_id}/reset-password",
    response_model=ApiResponse[None],
    summary="重置用户密码",
)
async def reset_password(
    request: Request,
    user_id: Annotated[int, Path(ge=1)],
    payload: UserResetPassword,
    actor: CurrentUser,
    service: UserServiceDep,
    _: None = Depends(require_permissions(Perm.USER_RESET_PASSWORD)),
) -> ApiResponse[None]:
    await service.reset_password(user_id, payload, actor)
    return success(None, request, message="密码已重置")


@router.post(
    "/{user_id}/force-logout",
    response_model=ApiResponse[None],
    summary="强制用户下线",
)
async def force_logout(
    request: Request,
    user_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: UserServiceDep,
    _: None = Depends(require_permissions(Perm.USER_FORCE_LOGOUT)),
) -> ApiResponse[None]:
    await service.force_logout(user_id, actor)
    return success(None, request, message="用户已强制下线")


@router.delete("/{user_id}", response_model=ApiResponse[None], summary="删除用户")
async def delete_user(
    request: Request,
    user_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: UserServiceDep,
    _: None = Depends(require_permissions(Perm.USER_DELETE)),
) -> ApiResponse[None]:
    await service.delete_user(user_id, actor)
    return success(None, request, message="deleted")
