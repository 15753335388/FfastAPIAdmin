"""安全基础能力：密码哈希、JWT 签发与解析。

令牌采用无状态 JWT，载荷只放用户 ID、令牌类型和标准时间/标识字段；
用户是否启用、拥有哪些权限始终在请求时从数据库读取。
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode

password_hash = PasswordHash.recommended()

# 用户不存在时也执行一次校验，降低通过响应时间枚举用户名的风险
_DUMMY_HASH = password_hash.hash("dummy-password-for-timing-protection")

TokenType = Literal["access", "refresh"]


@dataclass(frozen=True)
class TokenPayload:
    """签名与令牌类型校验通过后的最小载荷。"""

    user_id: int
    token_type: TokenType
    jti: str


def hash_password(password: str) -> str:
    """使用推荐算法（Argon2）生成不可逆密码哈希。"""
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """校验明文密码；损坏或格式异常的哈希按校验失败处理。"""
    try:
        return password_hash.verify(password, hashed_password)
    except Exception:
        return False


def verify_dummy_password(password: str) -> None:
    """用户不存在时消耗与正常校验接近的时间，降低用户名枚举风险。"""
    verify_password(password, _DUMMY_HASH)


def create_token(user_id: int, token_type: TokenType) -> str:
    """按令牌类型选择有效期并签发 JWT，`sub` 统一使用字符串避免跨语言精度问题。"""
    settings = get_settings()
    now = datetime.now(UTC)
    if token_type == "access":
        expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    else:
        expires_delta = timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "jti": uuid4().hex,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_token(token: str, expected_type: TokenType) -> TokenPayload:
    """校验签名、必填声明、过期时间与令牌类型；任何失败都转成统一的 401 业务异常。"""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "type", "exp", "iat", "jti"]},
        )
    except jwt.InvalidTokenError as exc:
        raise AppError(
            ErrorCode.TOKEN_INVALID,
            "登录凭证无效或已过期",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # access token 不能用于刷新，refresh token 也不能直接访问业务接口
    if payload.get("type") != expected_type:
        raise AppError(
            ErrorCode.TOKEN_INVALID,
            "登录凭证类型不正确",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # sub 由外部可修改的载荷进入，可被篡改为非数字，需要单独防御
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise AppError(
            ErrorCode.TOKEN_INVALID,
            "登录凭证无效或已过期",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return TokenPayload(user_id=user_id, token_type=expected_type, jti=str(payload["jti"]))
