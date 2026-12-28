"""认证辅助模型：令牌黑名单与一次性验证码。

黑名单保存已注销/已轮换令牌的 jti 直到原过期时间；验证码只保存答案哈希，
过期或校验后即删除，避免明文答案与重复使用。
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import MYSQL_TABLE_KWARGS, Base, TimestampMixin


class TokenBlacklist(TimestampMixin, Base):
    """sys_token_blacklist：被主动注销或轮换的令牌 jti。"""

    __tablename__ = "sys_token_blacklist"
    __table_args__ = (
        Index("ix_sys_token_blacklist_expires_at", "expires_at"),
        Index("ix_sys_token_blacklist_user_id", "user_id"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    token_type: Mapped[str] = mapped_column(String(10), nullable=False)
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    reason: Mapped[str] = mapped_column(String(50), nullable=False, default="")


class Captcha(TimestampMixin, Base):
    """sys_captcha：图形验证码答案哈希与有效期。"""

    __tablename__ = "sys_captcha"
    __table_args__ = (
        Index("ix_sys_captcha_expires_at", "expires_at"),
        MYSQL_TABLE_KWARGS,
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
