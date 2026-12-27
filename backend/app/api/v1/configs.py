"""系统配置路由：配置 CRUD 与公开配置读取。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import ConfigServiceDep, CurrentUser, PageDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.config import ConfigCreate, ConfigOut, ConfigUpdate

router = APIRouter(prefix="/configs", tags=["系统配置"])


@router.get("", response_model=ApiResponse[PageResult[ConfigOut]], summary="配置列表")
async def list_configs(
    request: Request,
    service: ConfigServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.CONFIG_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    group_name: Annotated[str | None, Query(max_length=50)] = None,
) -> ApiResponse[PageResult[ConfigOut]]:
    items, total = await service.list_configs(
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        group_name=group_name,
    )
    page_data = PageResult[ConfigOut](
        items=[ConfigOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(page_data, request)


@router.get("/public", response_model=ApiResponse[dict[str, str]], summary="公开配置")
async def get_public_configs(
    request: Request,
    current_user: CurrentUser,
    service: ConfigServiceDep,
) -> ApiResponse[dict[str, str]]:
    return success(await service.public_configs(), request)


@router.get("/{config_id}", response_model=ApiResponse[ConfigOut], summary="配置详情")
async def get_config(
    request: Request,
    config_id: Annotated[int, Path(ge=1)],
    service: ConfigServiceDep,
    _: None = Depends(require_permissions(Perm.CONFIG_READ)),
) -> ApiResponse[ConfigOut]:
    config = await service.get_config(config_id)
    return success(ConfigOut.model_validate(config), request)


@router.post(
    "",
    response_model=ApiResponse[ConfigOut],
    status_code=201,
    summary="创建配置",
)
async def create_config(
    request: Request,
    payload: ConfigCreate,
    service: ConfigServiceDep,
    _: None = Depends(require_permissions(Perm.CONFIG_CREATE)),
) -> ApiResponse[ConfigOut]:
    config = await service.create_config(payload)
    return success(ConfigOut.model_validate(config), request, message="created")


@router.patch("/{config_id}", response_model=ApiResponse[ConfigOut], summary="编辑配置")
async def update_config(
    request: Request,
    config_id: Annotated[int, Path(ge=1)],
    payload: ConfigUpdate,
    service: ConfigServiceDep,
    _: None = Depends(require_permissions(Perm.CONFIG_UPDATE)),
) -> ApiResponse[ConfigOut]:
    config = await service.update_config(config_id, payload)
    return success(ConfigOut.model_validate(config), request, message="updated")


@router.delete("/{config_id}", response_model=ApiResponse[None], summary="删除配置")
async def delete_config(
    request: Request,
    config_id: Annotated[int, Path(ge=1)],
    service: ConfigServiceDep,
    _: None = Depends(require_permissions(Perm.CONFIG_DELETE)),
) -> ApiResponse[None]:
    await service.delete_config(config_id)
    return success(None, request, message="deleted")
