"""菜单管理路由：菜单树、当前用户菜单与菜单 CRUD。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from app.api.deps import CurrentUser, MenuServiceDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse
from app.schemas.menu import MenuCreate, MenuOut, MenuUpdate

router = APIRouter(prefix="/menus", tags=["菜单管理"])


@router.get("", response_model=ApiResponse[list[MenuOut]], summary="菜单树")
async def list_menus(
    request: Request,
    service: MenuServiceDep,
    _: None = Depends(require_permissions(Perm.MENU_LIST)),
) -> ApiResponse[list[MenuOut]]:
    return success(await service.list_tree(), request)


@router.get("/my", response_model=ApiResponse[list[MenuOut]], summary="当前用户菜单")
async def list_my_menus(
    request: Request,
    current_user: CurrentUser,
    service: MenuServiceDep,
) -> ApiResponse[list[MenuOut]]:
    return success(await service.list_my_tree(current_user), request)


@router.get("/{menu_id}", response_model=ApiResponse[MenuOut], summary="菜单详情")
async def get_menu(
    request: Request,
    menu_id: Annotated[int, Path(ge=1)],
    service: MenuServiceDep,
    _: None = Depends(require_permissions(Perm.MENU_READ)),
) -> ApiResponse[MenuOut]:
    menu = await service.get_menu(menu_id)
    return success(MenuOut.model_validate(menu), request)


@router.post(
    "",
    response_model=ApiResponse[MenuOut],
    status_code=201,
    summary="创建菜单",
)
async def create_menu(
    request: Request,
    payload: MenuCreate,
    service: MenuServiceDep,
    _: None = Depends(require_permissions(Perm.MENU_CREATE)),
) -> ApiResponse[MenuOut]:
    menu = await service.create_menu(payload)
    return success(MenuOut.model_validate(menu), request, message="created")


@router.patch("/{menu_id}", response_model=ApiResponse[MenuOut], summary="编辑菜单")
async def update_menu(
    request: Request,
    menu_id: Annotated[int, Path(ge=1)],
    payload: MenuUpdate,
    service: MenuServiceDep,
    _: None = Depends(require_permissions(Perm.MENU_UPDATE)),
) -> ApiResponse[MenuOut]:
    menu = await service.update_menu(menu_id, payload)
    return success(MenuOut.model_validate(menu), request, message="updated")


@router.delete("/{menu_id}", response_model=ApiResponse[None], summary="删除菜单")
async def delete_menu(
    request: Request,
    menu_id: Annotated[int, Path(ge=1)],
    service: MenuServiceDep,
    _: None = Depends(require_permissions(Perm.MENU_DELETE)),
) -> ApiResponse[None]:
    await service.delete_menu(menu_id)
    return success(None, request, message="deleted")
