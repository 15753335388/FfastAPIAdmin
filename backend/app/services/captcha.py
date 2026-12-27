"""图形验证码服务：生成 SVG 图片并以哈希形式一次性存储答案。

不引入图片处理依赖，直接输出带干扰线的 SVG data URI；答案只保存 SHA-256
哈希，校验一次后即删除记录，防止重复使用。
"""

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.auth import Captcha
from app.repositories.auth import AuthRepository
from app.schemas.auth import CaptchaOut
from app.utils.time import utcnow

# 去除容易混淆的 0/O、1/I 等字符
_CAPTCHA_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CAPTCHA_LENGTH = 4


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


def _render_svg(code: str) -> str:
    """生成带随机颜色、干扰线与旋转角度的 SVG 验证码图片。"""
    width, height = 120, 40
    lines = []
    for _ in range(5):
        x1, y1 = secrets.randbelow(width), secrets.randbelow(height)
        x2, y2 = secrets.randbelow(width), secrets.randbelow(height)
        color = f"#{secrets.randbelow(0xAAAAAA) + 0x222222:06x}"
        lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="{color}" stroke-width="1" opacity="0.6"/>'
        )

    chars = []
    for index, char in enumerate(code):
        x = 14 + index * 26
        y = 28 + secrets.randbelow(5) - 2
        angle = secrets.randbelow(31) - 15
        color = f"#{secrets.randbelow(0x888888) + 0x222222:06x}"
        chars.append(
            f'<text x="{x}" y="{y}" font-size="24" font-family="monospace" '
            f'font-weight="bold" fill="{color}" '
            f'transform="rotate({angle} {x} {y})">{char}</text>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect width="100%" height="100%" fill="#f8fafc"/>'
        f"{''.join(lines)}{''.join(chars)}</svg>"
    )
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


class CaptchaService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = AuthRepository(session)

    async def create(self) -> CaptchaOut:
        """生成并保存一个验证码，返回验证码 ID 与图片 data URI。"""
        settings = get_settings()
        code = "".join(secrets.choice(_CAPTCHA_ALPHABET) for _ in range(_CAPTCHA_LENGTH))
        now = utcnow()
        expires_at = now + timedelta(minutes=settings.login_captcha_expire_minutes)
        captcha_id = uuid4().hex
        await self.repository.delete_expired_captchas(now)
        self.repository.add_captcha(
            Captcha(id=captcha_id, code_hash=_hash_code(code), expires_at=expires_at)
        )
        await self.session.commit()
        return CaptchaOut(
            captcha_id=captcha_id,
            image=_render_svg(code),
            expires_in=settings.login_captcha_expire_minutes * 60,
        )

    async def verify(self, captcha_id: str, code: str) -> bool:
        """校验并立即作废验证码；过期、错误或不存在均返回 False。"""
        record = await self.repository.get_captcha(captcha_id)
        if record is None:
            return False
        # 无论校验结果如何都删除，防止同一验证码被重复尝试
        await self.repository.delete_captcha(captcha_id)
        await self.session.commit()
        if record.expires_at < utcnow():
            return False
        return hmac.compare_digest(record.code_hash, _hash_code(code))
