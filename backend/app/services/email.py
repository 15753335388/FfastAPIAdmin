"""邮件发送服务：console 后端只记录日志，smtp 后端通过 aiosmtplib 发送纯文本邮件。

职责边界：只负责把一封邮件发出去或记录日志，不读写数据库、不决定重试策略
（任务状态与重试由任务执行器负责）。
"""

import logging
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import aiosmtplib

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmailService:
    """按配置选择 console / smtp 后端发送邮件。"""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def send(self, *, to: str, subject: str, content: str) -> str:
        """发送一封纯文本邮件，返回简短结果描述；参数不合法或发送失败时抛异常。"""
        recipient = to.strip()
        cleaned_subject = subject.strip()
        if not recipient or "@" not in recipient or any(ch in recipient for ch in "\r\n"):
            raise ValueError("收件人邮箱格式不正确")
        # 邮件头不能包含换行，避免头注入
        if not cleaned_subject or "\r" in cleaned_subject or "\n" in cleaned_subject:
            raise ValueError("邮件主题不能为空且不能包含换行")

        if self.settings.email_backend == "console":
            logger.info(
                "邮件（console 模式）收件人=%s 主题=%s 正文长度=%d",
                recipient,
                cleaned_subject,
                len(content),
            )
            return f"console:{recipient}"

        message = EmailMessage()
        message["From"] = formataddr((self.settings.smtp_from_name, self.settings.smtp_from))
        message["To"] = recipient
        message["Subject"] = cleaned_subject
        message["Message-ID"] = make_msgid()
        message.set_content(content or "")

        await aiosmtplib.send(
            message,
            hostname=self.settings.smtp_host,
            port=self.settings.smtp_port,
            username=self.settings.smtp_username or None,
            password=self.settings.smtp_password_value,
            use_tls=self.settings.smtp_use_tls,
            start_tls=self.settings.smtp_start_tls,
            timeout=self.settings.smtp_timeout,
        )
        logger.info("邮件已通过 SMTP 发送 收件人=%s 主题=%s", recipient, cleaned_subject)
        return f"smtp:{recipient}"
