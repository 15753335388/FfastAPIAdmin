"""组织架构路由：部门树、扁平选项与部门 CRUD。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from app.api.deps import CurrentUser, DepartmentServiceDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse
from app.schemas.department import (
    DepartmentCreate,
    DepartmentOptionOut,
    DepartmentOut,
    DepartmentUpdate,
)

router = APIRouter(prefix="/departments", tags=["组织架构"])


@router.get("", response_model=ApiResponse[list[DepartmentOut]], summary="部门树")
async def list_departments(
    request: Request,
    service: DepartmentServiceDep,
    _: None = Depends(require_permissions(Perm.DEPARTMENT_LIST)),
) -> ApiResponse[list[DepartmentOut]]:
    return success(await service.list_tree(), request)


@router.get(
    "/options",
    response_model=ApiResponse[list[DepartmentOptionOut]],
    summary="部门选项",
)
async def list_department_options(
    request: Request,
    current_user: CurrentUser,
    service: DepartmentServiceDep,
) -> ApiResponse[list[DepartmentOptionOut]]:
    return success(await service.list_options(), request)


@router.get("/{department_id}", response_model=ApiResponse[DepartmentOut], summary="部门详情")
async def get_department(
    request: Request,
    department_id: Annotated[int, Path(ge=1)],
    service: DepartmentServiceDep,
    _: None = Depends(require_permissions(Perm.DEPARTMENT_READ)),
) -> ApiResponse[DepartmentOut]:
    department = await service.get_department(department_id)
    return success(DepartmentOut.model_validate(department), request)


@router.post(
    "",
    response_model=ApiResponse[DepartmentOut],
    status_code=201,
    summary="创建部门",
)
async def create_department(
    request: Request,
    payload: DepartmentCreate,
    service: DepartmentServiceDep,
    _: None = Depends(require_permissions(Perm.DEPARTMENT_CREATE)),
) -> ApiResponse[DepartmentOut]:
    department = await service.create_department(payload)
    return success(DepartmentOut.model_validate(department), request, message="created")


@router.patch(
    "/{department_id}",
    response_model=ApiResponse[DepartmentOut],
    summary="编辑部门",
)
async def update_department(
    request: Request,
    department_id: Annotated[int, Path(ge=1)],
    payload: DepartmentUpdate,
    service: DepartmentServiceDep,
    _: None = Depends(require_permissions(Perm.DEPARTMENT_UPDATE)),
) -> ApiResponse[DepartmentOut]:
    department = await service.update_department(department_id, payload)
    return success(DepartmentOut.model_validate(department), request, message="updated")


@router.delete(
    "/{department_id}",
    response_model=ApiResponse[None],
    summary="删除部门",
)
async def delete_department(
    request: Request,
    department_id: Annotated[int, Path(ge=1)],
    service: DepartmentServiceDep,
    _: None = Depends(require_permissions(Perm.DEPARTMENT_DELETE)),
) -> ApiResponse[None]:
    await service.delete_department(department_id)
    return success(None, request, message="deleted")
