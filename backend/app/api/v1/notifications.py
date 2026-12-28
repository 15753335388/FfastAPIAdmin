"""站内通知路由：当前用户的通知列表/未读数/已读/删除，以及管理员发送通知。

除发送接口需要 `notification:send` 权限外，其余接口登录即可访问且仅作用于当前用户。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.deps import (
    CurrentUser,
    NotificationServiceDep,
    PageDep,
    require_permissions,
)
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse, PageResult
from app.schemas.notification import (
    MarkAllReadResult,
    NotificationOut,
    NotificationSend,
    NotificationSendResult,
    UnreadCountOut,
)

router = APIRouter(prefix="/notifications", tags=["消息通知"])


@router.get(
    "",
    response_model=ApiResponse[PageResult[NotificationOut]],
    summary="我的通知列表",
)
async def list_my_notifications(
    request: Request,
    actor: CurrentUser,
    service: NotificationServiceDep,
    pagination: PageDep,
    is_read: Annotated[bool | None, Query()] = None,
) -> ApiResponse[PageResult[NotificationOut]]:
    items, total = await service.list_mine(
        user_id=actor.id,
        page=pagination.page,
        page_size=pagination.page_size,
        is_read=is_read,
    )
    page_data = PageResult[NotificationOut](
        items=[NotificationOut.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return success(page_data, request)


@router.get(
    "/unread-count",
    response_model=ApiResponse[UnreadCountOut],
    summary="未读通知数",
)
async def get_unread_count(
    request: Request,
    actor: CurrentUser,
    service: NotificationServiceDep,
) -> ApiResponse[UnreadCountOut]:
    count = await service.unread_count(actor.id)
    return success(UnreadCountOut(count=count), request)


@router.post(
    "/read-all",
    response_model=ApiResponse[MarkAllReadResult],
    summary="全部标为已读",
)
async def mark_all_read(
    request: Request,
    actor: CurrentUser,
    service: NotificationServiceDep,
) -> ApiResponse[MarkAllReadResult]:
    updated = await service.mark_all_read(user_id=actor.id)
    return success(MarkAllReadResult(updated=updated), request, message="updated")


@router.post(
    "/send",
    response_model=ApiResponse[NotificationSendResult],
    summary="发送通知",
)
async def send_notification(
    request: Request,
    payload: NotificationSend,
    actor: CurrentUser,
    service: NotificationServiceDep,
    _: None = Depends(require_permissions(Perm.NOTIFICATION_SEND)),
) -> ApiResponse[NotificationSendResult]:
    result = await service.send(payload, actor)
    return success(result, request)


@router.post(
    "/{notification_id}/read",
    response_model=ApiResponse[NotificationOut],
    summary="标为已读",
)
async def mark_notification_read(
    request: Request,
    notification_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: NotificationServiceDep,
) -> ApiResponse[NotificationOut]:
    notification = await service.mark_read(user_id=actor.id, notification_id=notification_id)
    return success(NotificationOut.model_validate(notification), request, message="updated")


@router.delete(
    "/{notification_id}",
    response_model=ApiResponse[None],
    summary="删除通知",
)
async def delete_notification(
    request: Request,
    notification_id: Annotated[int, Path(ge=1)],
    actor: CurrentUser,
    service: NotificationServiceDep,
) -> ApiResponse[None]:
    await service.delete_mine(user_id=actor.id, notification_id=notification_id)
    return success(None, request, message="deleted")
