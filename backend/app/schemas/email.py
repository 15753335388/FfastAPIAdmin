"""独立发送邮件请求/响应模型。"""

from pydantic import BaseModel, EmailStr, Field, field_validator


class EmailSend(BaseModel):
    """向任意邮箱发送邮件的请求；收件人按大小写不敏感去重。"""

    to: list[EmailStr] = Field(min_length=1, max_length=50)
    subject: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=5000)

    @field_validator("to", mode="before")
    @classmethod
    def normalize_recipients(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        seen: set[str] = set()
        cleaned: list[str] = []
        for item in value:
            if item is None:
                continue
            text = str(item).strip()
            if not text:
                continue
            key = text.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(text)
        return cleaned

    @field_validator("subject")
    @classmethod
    def check_subject(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("邮件主题不能为空")
        if "\r" in cleaned or "\n" in cleaned:
            raise ValueError("邮件主题不能包含换行")
        return cleaned

    @field_validator("content")
    @classmethod
    def check_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("邮件正文不能为空")
        return cleaned


class EmailSendResult(BaseModel):
    """发送结果：按收件人拆分的异步邮件任务数。"""

    task_count: int
