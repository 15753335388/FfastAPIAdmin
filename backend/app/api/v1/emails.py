"""邮件发送路由：不依赖系统用户的独立发邮件入口，异步任务由 Celery worker 执行。"""

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUser, NotificationServiceDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse
from app.schemas.email import EmailSend, EmailSendResult

router = APIRouter(prefix="/emails", tags=["邮件发送"])


@router.post("/send", response_model=ApiResponse[EmailSendResult], summary="发送邮件")
async def send_email(
    request: Request,
    payload: EmailSend,
    actor: CurrentUser,
    service: NotificationServiceDep,
    _: None = Depends(require_permissions(Perm.EMAIL_SEND)),
) -> ApiResponse[EmailSendResult]:
    result = await service.send_email(payload, actor)
    return success(result, request)
