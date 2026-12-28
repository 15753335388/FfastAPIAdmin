"""认证辅助数据访问：令牌黑名单与验证码。

只组织查询/写入，不提交事务；事务边界由 service 控制。
"""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import Captcha, TokenBlacklist


class AuthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def is_blacklisted(self, jti: str) -> bool:
        stmt = select(TokenBlacklist.id).where(TokenBlacklist.jti == jti).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    async def get_blacklist(self, jti: str) -> TokenBlacklist | None:
        """按 jti 查询黑名单记录，返回包含到期时间的完整行供缓存回填使用。"""
        stmt = select(TokenBlacklist).where(TokenBlacklist.jti == jti).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    def add_blacklist(
        self,
        *,
        jti: str,
        token_type: str,
        user_id: int | None,
        expires_at: datetime,
        reason: str,
    ) -> TokenBlacklist:
        entry = TokenBlacklist(
            jti=jti,
            token_type=token_type,
            user_id=user_id,
            expires_at=expires_at,
            reason=reason,
        )
        self.session.add(entry)
        return entry

    async def delete_expired_blacklist(self, now: datetime) -> None:
        await self.session.execute(delete(TokenBlacklist).where(TokenBlacklist.expires_at < now))

    async def get_captcha(self, captcha_id: str) -> Captcha | None:
        stmt = select(Captcha).where(Captcha.id == captcha_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    def add_captcha(self, captcha: Captcha) -> Captcha:
        self.session.add(captcha)
        return captcha

    async def delete_captcha(self, captcha_id: str) -> None:
        await self.session.execute(delete(Captcha).where(Captcha.id == captcha_id))

    async def delete_expired_captchas(self, now: datetime) -> None:
        await self.session.execute(delete(Captcha).where(Captcha.expires_at < now))
