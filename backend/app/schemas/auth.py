"""认证接口的请求与响应模型。"""

from typing import Literal

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """登录凭据；长度限制用于在进入 Argon2 校验前挡住明显异常输入。"""

    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """请求体传递 refresh token，避免令牌出现在 URL 与访问日志中。"""

    refresh_token: str = Field(min_length=1, max_length=4096)


class TokenResponse(BaseModel):
    """令牌对；expires_in 仅表示 access_token 的剩余有效秒数。"""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
