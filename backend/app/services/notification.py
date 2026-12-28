"""站内通知业务服务：当前用户的通知操作与管理员发送通知（可同时异步发邮件）。"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.models.notification import Notification
from app.models.user import User
from app.repositories.notification import NotificationRepository
from app.repositories.user import UserRepository
from app.schemas.email import EmailSend, EmailSendResult
from app.schemas.notification import NotificationSend, NotificationSendResult
from app.services.common import commit_or_conflict
from app.services.task import TaskService
from app.services.task_handlers import TASK_EMAIL_SEND
from app.utils.time import utcnow


class NotificationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.notifications = NotificationRepository(session)
        self.users = UserRepository(session)
        self.tasks = TaskService(session)

    async def list_mine(
        self,
        *,
        user_id: int,
        page: int,
        page_size: int,
        is_read: bool | None = None,
    ) -> tuple[list[Notification], int]:
        return await self.notifications.list_mine(
            user_id=user_id, page=page, page_size=page_size, is_read=is_read
        )

    async def unread_count(self, user_id: int) -> int:
        return await self.notifications.unread_count(user_id)

    async def mark_read(self, *, user_id: int, notification_id: int) -> Notification:
        """把当前用户的一条通知标为已读；不存在或不属于当前用户时返回 404。"""
        notification = await self.notifications.get_mine(notification_id, user_id)
        if notification is None:
            raise AppError(ErrorCode.NOT_FOUND, "通知不存在", status_code=404)
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = utcnow()
            await commit_or_conflict(self.session, "更新通知状态失败，请稍后重试")
        return notification

    async def mark_all_read(self, *, user_id: int) -> int:
        updated = await self.notifications.mark_all_read(user_id)
        # Core UPDATE 也需要提交事务
        await commit_or_conflict(self.session, "更新通知状态失败，请稍后重试")
        return updated

    async def delete_mine(self, *, user_id: int, notification_id: int) -> None:
        notification = await self.notifications.get_mine(notification_id, user_id)
        if notification is None:
            raise AppError(ErrorCode.NOT_FOUND, "通知不存在", status_code=404)
        await self.notifications.delete_mine(notification.id)
        await commit_or_conflict(self.session, "删除通知失败，请稍后重试")

    async def send_email(self, payload: EmailSend, actor: User) -> EmailSendResult:
        """向任意邮箱发送邮件：按收件人逐个创建 email.send 任务，不创建站内通知。"""
        tasks = [
            self.tasks.enqueue_in_session(
                task_type=TASK_EMAIL_SEND,
                payload={
                    "to": str(recipient),
                    "subject": payload.subject,
                    "content": payload.content,
                },
                actor=actor,
            )
            for recipient in payload.to
        ]
        await commit_or_conflict(self.session, "发送邮件失败，请稍后重试")
        for task in tasks:
            await self.tasks.dispatch_task(task.id)
        return EmailSendResult(task_count=len(tasks))

    async def send(self, payload: NotificationSend, actor: User) -> NotificationSendResult:
        """向全部启用用户或指定用户发送站内通知，可选同时创建异步邮件任务。"""
        if payload.target_type == "all":
            recipients = await self.users.list_active_recipients()
        else:
            recipients = await self.users.list_by_ids(payload.user_ids)
            if len(recipients) != len(payload.user_ids):
                raise AppError(ErrorCode.BAD_REQUEST, "部分用户不存在", status_code=400)
        if not recipients:
            raise AppError(ErrorCode.BAD_REQUEST, "没有可接收通知的用户", status_code=400)

        rows = [
            Notification(
                user_id=recipient.id,
                title=payload.title,
                content=payload.content,
                level=payload.level,
                is_read=False,
                sender_id=actor.id,
                sender_name=actor.username,
            )
            for recipient in recipients
        ]
        self.session.add_all(rows)

        email_tasks = []
        if payload.also_email:
            for recipient in recipients:
                if not recipient.email:
                    continue
                email_tasks.append(
                    self.tasks.enqueue_in_session(
                        task_type=TASK_EMAIL_SEND,
                        payload={
                            "to": recipient.email,
                            "subject": payload.title,
                            "content": payload.content,
                        },
                        actor=actor,
                    )
                )
        await commit_or_conflict(self.session, "发送通知失败，请稍后重试")

        # 通知已落库后再派发邮件任务；入队失败会在任务表标记 failed，不影响通知本身
        for task in email_tasks:
            await self.tasks.dispatch_task(task.id)

        return NotificationSendResult(
            notification_count=len(rows),
            email_task_count=len(email_tasks),
        )
