"""异步任务管理路由：任务列表、详情与手动重试。"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import CurrentUser, PageDep, TaskServiceDep, require_permissions
from app.api.responses import success as success_response
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.task import TaskOut

router = APIRouter(prefix="/tasks", tags=["任务管理"])


@router.get("", response_model=ApiResponse[PageResult[TaskOut]], summary="任务列表")
async def list_tasks(
    request: Request,
    actor: CurrentUser,
    service: TaskServiceDep,
    pagination: PageDep,
    _: None = Depends(require_permissions(Perm.TASK_LIST)),
    status: Annotated[str | None, Query(max_length=20)] = None,
    task_type: Annotated[str | None, Query(max_length=100)] = None,
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    created_from: Annotated[datetime | None, Query()] = None,
    created_to: Annotated[datetime | None, Query()] = None,
) -> ApiResponse[PageResult[TaskOut]]:
    items, total = await service.list_tasks(
        page=pagination.page,
        page_size=pagination.page_size,
        status=status,
        task_type=task_type,
        keyword=keyword,
        created_from=created_from,
        created_to=created_to,
    )
    page_data = PageResult[TaskOut](
        items=[TaskOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success_response(page_data, request)


@router.get("/{task_id}", response_model=ApiResponse[TaskOut], summary="任务详情")
async def get_task(
    request: Request,
    task_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: TaskServiceDep,
    _: None = Depends(require_permissions(Perm.TASK_READ)),
) -> ApiResponse[TaskOut]:
    task = await service.get_task(task_id)
    return success_response(TaskOut.model_validate(task), request)


@router.post("/{task_id}/retry", response_model=ApiResponse[TaskOut], summary="重试任务")
async def retry_task(
    request: Request,
    task_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: TaskServiceDep,
    _: None = Depends(require_permissions(Perm.TASK_RETRY)),
) -> ApiResponse[TaskOut]:
    task = await service.retry_task(task_id)
    return success_response(TaskOut.model_validate(task), request, message="任务已重新提交")
