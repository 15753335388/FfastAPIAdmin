"""审计日志路由：操作日志与登录日志的分页查询。"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import LogServiceDep, PageDep, require_permissions
from app.api.responses import success as success_response
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.log import LoginLogOut, OperationLogOut

router = APIRouter(prefix="/logs", tags=["日志管理"])


@router.get(
    "/operations",
    response_model=ApiResponse[PageResult[OperationLogOut]],
    summary="操作日志列表",
)
async def list_operation_logs(
    request: Request,
    service: LogServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.LOG_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    method: Annotated[str | None, Query(max_length=10)] = None,
    success: Annotated[bool | None, Query()] = None,
    created_from: Annotated[datetime | None, Query()] = None,
    created_to: Annotated[datetime | None, Query()] = None,
) -> ApiResponse[PageResult[OperationLogOut]]:
    items, total = await service.list_operations(
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        method=method,
        success=success,
        created_from=created_from,
        created_to=created_to,
    )
    page_data = PageResult[OperationLogOut](
        items=[OperationLogOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success_response(page_data, request)


@router.get(
    "/logins",
    response_model=ApiResponse[PageResult[LoginLogOut]],
    summary="登录日志列表",
)
async def list_login_logs(
    request: Request,
    service: LogServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.LOG_LIST)),
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    success: Annotated[bool | None, Query()] = None,
    created_from: Annotated[datetime | None, Query()] = None,
    created_to: Annotated[datetime | None, Query()] = None,
) -> ApiResponse[PageResult[LoginLogOut]]:
    items, total = await service.list_logins(
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        success=success,
        created_from=created_from,
        created_to=created_to,
    )
    page_data = PageResult[LoginLogOut](
        items=[LoginLogOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success_response(page_data, request)
