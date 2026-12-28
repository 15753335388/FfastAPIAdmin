"""站内通知请求/响应模型。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NotificationLevel = Literal["info", "success", "warning", "error"]


class NotificationOut(BaseModel):
    """单条站内通知输出；内容按纯文本处理。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    content: str
    level: str
    is_read: bool
    read_at: datetime | None
    sender_id: int | None
    sender_name: str | None
    created_at: datetime


class UnreadCountOut(BaseModel):
    count: int


class MarkAllReadResult(BaseModel):
    updated: int


class NotificationSend(BaseModel):
    """管理员发送通知请求。"""

    title: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=2000)
    level: NotificationLevel = "info"
    target_type: Literal["all", "users"] = "all"
    user_ids: list[int] = Field(default_factory=list)
    also_email: bool = False

    @field_validator("title", "content")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("内容不能为空")
        return cleaned

    @field_validator("title")
    @classmethod
    def reject_newline_in_title(cls, value: str) -> str:
        if "\r" in value or "\n" in value:
            raise ValueError("标题不能包含换行")
        return value

    @field_validator("user_ids")
    @classmethod
    def check_user_ids(cls, value: list[int]) -> list[int]:
        if any(item <= 0 for item in value):
            raise ValueError("用户 ID 必须为正整数")
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def check_target(self) -> "NotificationSend":
        if self.target_type == "users" and not self.user_ids:
            raise ValueError("请选择接收通知的用户")
        if self.target_type == "all":
            self.user_ids = []
        return self


class NotificationSendResult(BaseModel):
    """发送结果：通知写入数与创建的邮件任务数。"""

    notification_count: int
    email_task_count: int
