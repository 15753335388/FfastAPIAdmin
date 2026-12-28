"""认证业务：登录、刷新令牌、退出登录、修改密码以及按令牌恢复当前用户。

令牌本身只证明“曾登录成功”；账号是否存在、是否启用、令牌版本、黑名单与
密码策略每次都在这里实时查库，因此停用账号、强制下线、改密与退出登录都
能立即生效。
"""

import math
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.logging import client_ip_var
from app.core.security import (
    TokenPayload,
    create_token,
    decode_token,
    hash_password,
    verify_dummy_password,
    verify_password,
)
from app.models.user import User
from app.repositories.auth import AuthRepository
from app.repositories.log import LogRepository
from app.repositories.user import UserRepository
from app.schemas.auth import ChangePasswordRequest, TokenResponse
from app.services.captcha import CaptchaService
from app.services.common import commit_or_conflict
from app.services.log import record_login_log
from app.services.login_guard import recent_failures as redis_recent_failures
from app.services.token_blacklist import cache_blacklisted, is_blacklisted
from app.utils.time import utcnow

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.auth = AuthRepository(session)
        self.logs = LogRepository(session)

    @staticmethod
    def _issue_tokens(user: User) -> TokenResponse:
        """同时签发 access/refresh 两种令牌，并写入当前 token_version。"""
        settings = get_settings()
        return TokenResponse(
            access_token=create_token(user.id, "access", user.token_version),
            refresh_token=create_token(user.id, "refresh", user.token_version),
            expires_in=settings.access_token_expire_minutes * 60,
            must_change_password=user.must_change_password,
        )

    @staticmethod
    def _is_password_expired(user: User, now) -> bool:
        settings = get_settings()
        if settings.password_expire_days <= 0 or user.password_changed_at is None:
            return False
        return now - user.password_changed_at > timedelta(days=settings.password_expire_days)

    async def login(
        self,
        username: str,
        password: str,
        *,
        captcha_id: str | None = None,
        captcha_code: str | None = None,
    ) -> TokenResponse:
        """校验限流、锁定、验证码与密码；用户名错误与密码错误返回相同提示。"""
        settings = get_settings()
        now = utcnow()
        ip = client_ip_var.get()
        recent_failures = await redis_recent_failures(username, ip)
        if recent_failures is None:
            # Redis 未配置或不可用时回退 MySQL 登录日志统计
            since = now - timedelta(minutes=settings.login_rate_limit_window_minutes)
            recent_failures = await self.logs.count_recent_failures(
                username=username, ip=ip, since=since
            )

        if recent_failures >= settings.login_rate_limit_max:
            await record_login_log(username=username, success=False, reason="登录过于频繁")
            raise AppError(
                ErrorCode.RATE_LIMITED,
                "登录尝试过于频繁，请稍后再试",
                status_code=429,
            )

        user = await self.users.get_for_login(username)
        if user is not None and user.locked_until is not None and user.locked_until > now:
            remaining = max(1, math.ceil((user.locked_until - now).total_seconds() / 60))
            await record_login_log(
                username=user.username, success=False, reason="账号已锁定", user_id=user.id
            )
            raise AppError(
                ErrorCode.ACCOUNT_LOCKED,
                f"账号已锁定，请约 {remaining} 分钟后重试",
                status_code=423,
                data={"retry_after_minutes": remaining},
            )

        captcha_threshold = settings.login_captcha_after_failures
        needs_captcha = captcha_threshold > 0 and (
            (user is not None and user.failed_login_attempts >= captcha_threshold)
            or recent_failures >= captcha_threshold
        )
        if needs_captcha:
            if not captcha_id or not captcha_code:
                await record_login_log(
                    username=username,
                    success=False,
                    reason="需要验证码",
                    user_id=user.id if user else None,
                )
                raise AppError(
                    ErrorCode.CAPTCHA_INVALID,
                    "请输入验证码",
                    status_code=400,
                    data={"captcha_required": True},
                )
            if not await CaptchaService(self.session).verify(captcha_id, captcha_code):
                await record_login_log(
                    username=username,
                    success=False,
                    reason="验证码错误",
                    user_id=user.id if user else None,
                )
                raise AppError(
                    ErrorCode.CAPTCHA_INVALID,
                    "验证码错误或已过期",
                    status_code=400,
                    data={"captcha_required": True},
                )

        if user is None:
            verify_dummy_password(password)
            password_valid = False
        else:
            password_valid = verify_password(password, user.hashed_password)

        if user is None or not password_valid:
            if user is None:
                await record_login_log(username=username, success=False, reason="用户不存在")
                raise AppError(
                    ErrorCode.INVALID_CREDENTIALS,
                    "用户名或密码错误",
                    status_code=401,
                    headers=_UNAUTHORIZED_HEADERS,
                )

            user.failed_login_attempts += 1
            locked = False
            if user.failed_login_attempts >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_login_attempts = 0
                locked = True
            await self.session.commit()
            await record_login_log(
                username=user.username, success=False, reason="密码错误", user_id=user.id
            )
            if locked:
                raise AppError(
                    ErrorCode.ACCOUNT_LOCKED,
                    f"连续登录失败次数过多，账号已锁定 {settings.login_lock_minutes} 分钟",
                    status_code=423,
                    data={"retry_after_minutes": settings.login_lock_minutes},
                )
            raise AppError(
                ErrorCode.INVALID_CREDENTIALS,
                "用户名或密码错误",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )

        if not user.is_active:
            await record_login_log(
                username=user.username, success=False, reason="账号已停用", user_id=user.id
            )
            raise AppError(ErrorCode.ACCOUNT_DISABLED, "账号已停用", status_code=403)

        changed = False
        if user.failed_login_attempts or user.locked_until is not None:
            user.failed_login_attempts = 0
            user.locked_until = None
            changed = True
        if not user.must_change_password and self._is_password_expired(user, now):
            user.must_change_password = True
            changed = True
        if changed:
            await self.session.commit()

        await record_login_log(
            username=user.username, success=True, reason="登录成功", user_id=user.id
        )
        return self._issue_tokens(user)

    async def refresh(self, refresh_token: str) -> TokenResponse:
        """轮换刷新令牌：旧 refresh 立即作废，重复使用视为重放并注销全部会话。"""
        settings = get_settings()
        payload = decode_token(refresh_token, "refresh")
        now = utcnow()
        user = await self.users.get_by_id(payload.user_id)
        if user is None:
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证无效或已过期",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )

        if await is_blacklisted(self.auth, payload.jti):
            # 重放检测：旧令牌再次出现，递增版本号让该用户所有已签发令牌失效
            user.token_version += 1
            await self.session.commit()
            await record_login_log(
                username=user.username,
                success=False,
                reason="刷新令牌重放",
                user_id=user.id,
            )
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证已失效，请重新登录",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )

        if not user.is_active:
            raise AppError(ErrorCode.ACCOUNT_DISABLED, "账号已停用", status_code=403)
        if payload.ver != user.token_version:
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证已失效，请重新登录",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )

        refresh_expires_at = now + timedelta(days=settings.refresh_token_expire_days)
        # 先写 Redis 再提交 MySQL：Redis 写入成功后即使数据库提交失败，
        # 旧 refresh 也已失效（fail closed）
        await cache_blacklisted(payload.jti, refresh_expires_at)
        try:
            self.auth.add_blacklist(
                jti=payload.jti,
                token_type="refresh",
                user_id=user.id,
                expires_at=refresh_expires_at,
                reason="rotated",
            )
            await self.auth.delete_expired_blacklist(now)
            await self.session.commit()
        except IntegrityError:
            # 并发使用同一 refresh：唯一约束兜底，按重放处理
            await self.session.rollback()
            fresh_user = await self.users.get_by_id(payload.user_id)
            if fresh_user is not None:
                fresh_user.token_version += 1
                await self.session.commit()
                await record_login_log(
                    username=fresh_user.username,
                    success=False,
                    reason="刷新令牌重放",
                    user_id=fresh_user.id,
                )
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证已失效，请重新登录",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            ) from None

        return self._issue_tokens(user)

    async def logout(
        self, user: User, payload: TokenPayload, refresh_token: str | None = None
    ) -> None:
        """退出登录：注销当前 access 令牌，并尽力注销同用户的 refresh 令牌。"""
        settings = get_settings()
        now = utcnow()
        access_expires_at = now + timedelta(minutes=settings.access_token_expire_minutes)

        refresh_to_blacklist: tuple[str, datetime] | None = None
        if refresh_token:
            try:
                refresh_payload = decode_token(refresh_token, "refresh")
            except AppError:
                refresh_payload = None
            if (
                refresh_payload is not None
                and refresh_payload.user_id == user.id
                and refresh_payload.ver == user.token_version
                and not await is_blacklisted(self.auth, refresh_payload.jti)
            ):
                refresh_expires_at = now + timedelta(days=settings.refresh_token_expire_days)
                refresh_to_blacklist = (refresh_payload.jti, refresh_expires_at)

        # 先写 Redis 再提交 MySQL（fail closed）：即使数据库提交失败，令牌也已失效
        await cache_blacklisted(payload.jti, access_expires_at)
        if refresh_to_blacklist is not None:
            await cache_blacklisted(*refresh_to_blacklist)

        self.auth.add_blacklist(
            jti=payload.jti,
            token_type="access",
            user_id=user.id,
            expires_at=access_expires_at,
            reason="logout",
        )
        if refresh_to_blacklist is not None:
            self.auth.add_blacklist(
                jti=refresh_to_blacklist[0],
                token_type="refresh",
                user_id=user.id,
                expires_at=refresh_to_blacklist[1],
                reason="logout",
            )
        await self.auth.delete_expired_blacklist(now)
        await commit_or_conflict(self.session, "退出登录失败，请稍后重试")

    async def change_password(self, user: User, payload: ChangePasswordRequest) -> TokenResponse:
        """当前用户修改密码；成功后递增令牌版本并返回新令牌对。"""
        if not verify_password(payload.old_password, user.hashed_password):
            raise AppError(ErrorCode.BAD_REQUEST, "原密码不正确", status_code=400)
        if payload.new_password == payload.old_password:
            raise AppError(ErrorCode.BAD_REQUEST, "新密码不能与原密码相同", status_code=400)

        user.hashed_password = hash_password(payload.new_password)
        user.password_changed_at = utcnow()
        user.must_change_password = False
        user.token_version += 1
        user.failed_login_attempts = 0
        user.locked_until = None
        await commit_or_conflict(self.session, "密码修改失败，请稍后重试")
        return self._issue_tokens(user)

    async def get_current_user(self, payload: TokenPayload) -> User:
        """按令牌载荷加载用户，并校验启用状态、令牌版本与黑名单。"""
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
        if payload.ver != user.token_version or await is_blacklisted(self.auth, payload.jti):
            raise AppError(
                ErrorCode.TOKEN_INVALID,
                "登录凭证已失效，请重新登录",
                status_code=401,
                headers=_UNAUTHORIZED_HEADERS,
            )
        return user
