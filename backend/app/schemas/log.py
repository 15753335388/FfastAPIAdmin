"""审计日志输出模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OperationLogOut(BaseModel):
    """操作日志输出；summary 已在写入前脱敏。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    username: str | None
    method: str
    path: str
    action: str
    resource: str
    status_code: int
    success: bool
    duration_ms: int
    ip: str
    user_agent: str
    request_id: str
    summary: str
    created_at: datetime


class LoginLogOut(BaseModel):
    """登录日志输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    username: str
    success: bool
    reason: str
    ip: str
    user_agent: str
    request_id: str
    created_at: datetime
