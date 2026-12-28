"""运维配置敏感字段加密与 SSH 公钥派生工具。

使用 `OPS_SECRET_KEY`（Fernet key）对 GitHub Token、SSH 私钥/密码、SMTP 密码等
敏感值加密后存入数据库；密钥未配置或密文无法解密时抛出明确异常，绝不回退明文。
"""

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import serialization

from app.core.config import get_settings


class SecretCryptoError(ValueError):
    """敏感配置加密/解密失败（密钥未配置、无效或密文损坏）。"""


def _fernet() -> Fernet:
    key = get_settings().ops_secret_key_value
    if not key:
        raise SecretCryptoError("未配置 OPS_SECRET_KEY，无法保存或读取敏感配置")
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise SecretCryptoError("OPS_SECRET_KEY 不是合法的 Fernet 密钥") from exc


def encrypt_secret(value: str) -> str:
    """加密单个敏感字符串，返回可存入数据库的密文。"""
    if value == "":
        return ""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str | None) -> str:
    """解密敏感字符串；空值返回空字符串。"""
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretCryptoError("敏感配置解密失败，请检查 OPS_SECRET_KEY 是否变更") from exc


def derive_ssh_public_key(private_key: str) -> str:
    """由 OpenSSH 私钥派生公钥文本；格式不支持或私钥带口令时抛 ValueError。"""
    if not private_key.strip():
        return ""
    try:
        key = serialization.load_ssh_private_key(private_key.encode("utf-8"), password=None)
    except Exception as exc:  # noqa: BLE001 - cryptography 对畸形输入抛出多种异常
        raise ValueError("SSH 私钥格式无效或已加密（请粘贴未设置口令的 OpenSSH 私钥）") from exc
    public = key.public_key().public_bytes(
        encoding=serialization.Encoding.OpenSSH,
        format=serialization.PublicFormat.OpenSSH,
    )
    return public.decode("utf-8")
