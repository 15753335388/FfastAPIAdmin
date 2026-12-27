"""数据字典路由：字典类型/字典项 CRUD 与按编码读取启用项。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import CurrentUser, DictServiceDep, PageDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.dict import (
    DictItemCreate,
    DictItemOut,
    DictItemUpdate,
    DictTypeCreate,
    DictTypeOut,
    DictTypeUpdate,
)

router = APIRouter(prefix="/dicts", tags=["数据字典"])


@router.get("", response_model=ApiResponse[PageResult[DictTypeOut]], summary="字典类型列表")
async def list_dict_types(
    request: Request,
    service: DictServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.DICT_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    is_enabled: Annotated[bool | None, Query()] = None,
) -> ApiResponse[PageResult[DictTypeOut]]:
    items, total = await service.list_types(
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        is_enabled=is_enabled,
    )
    page_data = PageResult[DictTypeOut](
        items=[DictTypeOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(page_data, request)


@router.get(
    "/code/{code}",
    response_model=ApiResponse[list[DictItemOut]],
    summary="按编码获取启用字典项",
)
async def get_dict_items_by_code(
    request: Request,
    code: Annotated[str, Path(max_length=100)],
    current_user: CurrentUser,
    service: DictServiceDep,
) -> ApiResponse[list[DictItemOut]]:
    items = await service.get_items_by_code(code)
    return success([DictItemOut.model_validate(item) for item in items], request)


@router.get("/{type_id}", response_model=ApiResponse[DictTypeOut], summary="字典类型详情")
async def get_dict_type(
    request: Request,
    type_id: Annotated[int, Path(ge=1)],
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_READ)),
) -> ApiResponse[DictTypeOut]:
    dict_type = await service.get_type(type_id)
    return success(DictTypeOut.model_validate(dict_type), request)


@router.post(
    "",
    response_model=ApiResponse[DictTypeOut],
    status_code=201,
    summary="创建字典类型",
)
async def create_dict_type(
    request: Request,
    payload: DictTypeCreate,
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_CREATE)),
) -> ApiResponse[DictTypeOut]:
    dict_type = await service.create_type(payload)
    return success(DictTypeOut.model_validate(dict_type), request, message="created")


@router.patch("/{type_id}", response_model=ApiResponse[DictTypeOut], summary="编辑字典类型")
async def update_dict_type(
    request: Request,
    type_id: Annotated[int, Path(ge=1)],
    payload: DictTypeUpdate,
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_UPDATE)),
) -> ApiResponse[DictTypeOut]:
    dict_type = await service.update_type(type_id, payload)
    return success(DictTypeOut.model_validate(dict_type), request, message="updated")


@router.delete("/{type_id}", response_model=ApiResponse[None], summary="删除字典类型")
async def delete_dict_type(
    request: Request,
    type_id: Annotated[int, Path(ge=1)],
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_DELETE)),
) -> ApiResponse[None]:
    await service.delete_type(type_id)
    return success(None, request, message="deleted")


@router.post(
    "/{type_id}/items",
    response_model=ApiResponse[DictItemOut],
    status_code=201,
    summary="创建字典项",
)
async def create_dict_item(
    request: Request,
    type_id: Annotated[int, Path(ge=1)],
    payload: DictItemCreate,
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_CREATE)),
) -> ApiResponse[DictItemOut]:
    item = await service.create_item(type_id, payload)
    return success(DictItemOut.model_validate(item), request, message="created")


@router.patch(
    "/{type_id}/items/{item_id}",
    response_model=ApiResponse[DictItemOut],
    summary="编辑字典项",
)
async def update_dict_item(
    request: Request,
    type_id: Annotated[int, Path(ge=1)],
    item_id: Annotated[int, Path(ge=1)],
    payload: DictItemUpdate,
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_UPDATE)),
) -> ApiResponse[DictItemOut]:
    item = await service.update_item(type_id, item_id, payload)
    return success(DictItemOut.model_validate(item), request, message="updated")


@router.delete(
    "/{type_id}/items/{item_id}",
    response_model=ApiResponse[None],
    summary="删除字典项",
)
async def delete_dict_item(
    request: Request,
    type_id: Annotated[int, Path(ge=1)],
    item_id: Annotated[int, Path(ge=1)],
    service: DictServiceDep,
    _: None = Depends(require_permissions(Perm.DICT_DELETE)),
) -> ApiResponse[None]:
    await service.delete_item(type_id, item_id)
    return success(None, request, message="deleted")
