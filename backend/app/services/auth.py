"""认证业务：登录、刷新令牌以及按用户 ID 恢复当前用户。

令牌本身只证明“曾登录成功”；账号是否存在、是否启用每次都在这里实时查库，
因此停用账号会立即阻断后续访问与刷新。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.security import (
    create_token,
    decode_token,
    verify_dummy_password,
    verify_password,
)
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.auth import TokenResponse

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)

    @staticmethod
    def _issue_tokens(user_id: int) -> TokenResponse:
        """同时签发 access/refresh 两种令牌，客户端按 type 区分使用。"""
        settings = get_settings()
        return TokenResponse(
            access_token=create_token(user_id, "access"),
            refresh_token=create_token(user_id, "refresh"),
            expires_in=settings.access_token_expire_minutes * 60,
        )

    async def login(self, username: str, password: str) -> TokenResponse:
        """校验账号密码；用户名错误与密码错误返回相同提示，且执行等时校验。"""
        user = await self.users.get_for_login(username)
        if user is None:
            verify_dummy_password(password)
            password_valid = False
        else:
            password_valid = verify_password(password, user.hashed_password)

        if user is None or not password_valid:
            raise AppError(
                ErrorCode.INVALID_CREDENTIALS,
                "用户名或密码错误",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )
        if not user.is_active:
            raise AppError(ErrorCode.ACCOUNT_DISABLED, "账号已停用", status_code=403)
        return self._issue_tokens(user.id)

    async def refresh(self, refresh_token: str) -> TokenResponse:
        """验证刷新令牌并重新签发令牌对；账号被停用或删除后刷新会失败。"""
        payload = decode_token(refresh_token, "refresh")
        user = await self.users.get_by_id(payload.user_id)
        if user is None:
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证无效或已过期",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )
        if not user.is_active:
            raise AppError(ErrorCode.ACCOUNT_DISABLED, "账号已停用", status_code=403)
        return self._issue_tokens(user.id)

    async def get_current_user(self, user_id: int) -> User:
        """按 access token 中的用户 ID 加载完整用户，统一处理已删除/已停用情况。"""
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证无效或已过期",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )
        if not user.is_active:
            raise AppError(ErrorCode.ACCOUNT_DISABLED, "账号已停用", status_code=403)
        return user
