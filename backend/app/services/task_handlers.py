"""任务类型与处理器注册表。

新增异步任务类型时：在此编写 `async def handler(session, payload) -> str` 并登记到
`TASK_HANDLERS`；handler 抛出的异常会被执行器统一记录、重试或标记失败。
"""

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.email import EmailService

TaskHandler = Callable[[AsyncSession, dict], Awaitable[str]]

TASK_EMAIL_SEND = "email.send"


async def handle_email_send(_: AsyncSession, payload: dict) -> str:
    """发送单封邮件；payload 包含 to / subject / content。"""
    to = str(payload.get("to") or "")
    subject = str(payload.get("subject") or "")
    content = str(payload.get("content") or "")
    result = await EmailService().send(to=to, subject=subject, content=content)
    return f"已发送邮件至 {to}（{result}）"


TASK_HANDLERS: dict[str, TaskHandler] = {
    TASK_EMAIL_SEND: handle_email_send,
}
