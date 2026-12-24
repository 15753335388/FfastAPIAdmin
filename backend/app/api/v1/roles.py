"""角色管理路由；权限码负责功能入口控制，内置角色与越权限制由 RoleService 执行。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import CurrentUser, PageDep, RoleServiceDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.role import RoleCreate, RoleOut, RoleUpdate

router = APIRouter(prefix="/roles", tags=["角色管理"])


@router.get("", response_model=ApiResponse[PageResult[RoleOut]], summary="角色列表")
async def list_roles(
    request: Request,
    service: RoleServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.ROLE_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
) -> ApiResponse[PageResult[RoleOut]]:
    items, total = await service.list_roles(
        page=pagination.page, page_size=pagination.page_size, keyword=keyword
    )
    page_data = PageResult[RoleOut](
        items=[RoleOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(page_data, request)


@router.get("/{role_id}", response_model=ApiResponse[RoleOut], summary="角色详情")
async def get_role(
    request: Request,
    role_id: Annotated[int, Path(ge=1)],
    service: RoleServiceDep,
    _: None = Depends(require_permissions(Perm.ROLE_READ)),
) -> ApiResponse[RoleOut]:
    role = await service.get_role(role_id)
    return success(RoleOut.model_validate(role), request)


@router.post(
    "",
    response_model=ApiResponse[RoleOut],
    status_code=201,
    summary="创建角色",
)
async def create_role(
    request: Request,
    payload: RoleCreate,
    actor: CurrentUser,
    service: RoleServiceDep,
    _: None = Depends(require_permissions(Perm.ROLE_CREATE)),
) -> ApiResponse[RoleOut]:
    role = await service.create_role(payload, actor)
    return success(RoleOut.model_validate(role), request, message="created")


@router.patch("/{role_id}", response_model=ApiResponse[RoleOut], summary="编辑角色")
async def update_role(
    request: Request,
    role_id: Annotated[int, Path(ge=1)],
    payload: RoleUpdate,
    actor: CurrentUser,
    service: RoleServiceDep,
    _: None = Depends(require_permissions(Perm.ROLE_UPDATE)),
) -> ApiResponse[RoleOut]:
    role = await service.update_role(role_id, payload, actor)
    return success(RoleOut.model_validate(role), request, message="updated")


@router.delete("/{role_id}", response_model=ApiResponse[None], summary="删除角色")
async def delete_role(
    request: Request,
    role_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: RoleServiceDep,
    _: None = Depends(require_permissions(Perm.ROLE_DELETE)),
) -> ApiResponse[None]:
    await service.delete_role(role_id, actor)
    return success(None, request, message="deleted")
