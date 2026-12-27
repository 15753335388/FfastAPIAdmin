"""认证接口的请求与响应模型。"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.security import validate_password_strength


class LoginRequest(BaseModel):
    """登录凭据；长度限制用于在进入 Argon2 校验前挡住明显异常输入。"""

    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)
    captcha_id: str | None = Field(default=None, max_length=36)
    captcha_code: str | None = Field(default=None, max_length=10)


class RefreshRequest(BaseModel):
    """请求体传递 refresh token，避免令牌出现在 URL 与访问日志中。"""

    refresh_token: str = Field(min_length=1, max_length=4096)


class TokenResponse(BaseModel):
    """令牌对；expires_in 仅表示 access_token 的剩余有效秒数。"""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    must_change_password: bool = False


class LogoutRequest(BaseModel):
    """退出登录可选携带 refresh token，以便同时注销该刷新令牌。"""

    refresh_token: str | None = Field(default=None, max_length=4096)


class ChangePasswordRequest(BaseModel):
    """当前用户修改自己的密码。"""

    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        return validate_password_strength(value)


class CaptchaOut(BaseModel):
    """图形验证码响应。"""

    captcha_id: str
    image: str
    expires_in: int
