"""审计日志脱敏与请求摘要工具。

原则：先脱敏再序列化，任何解析失败的原始请求体都不保存，避免密码等敏感
字段以明文进入日志；摘要只保留有限长度，防止日志表被大请求撑爆。
"""

import json
import re
from typing import Any
from urllib.parse import parse_qsl, quote

MAX_SUMMARY_LENGTH = 500

# 键名包含以下片段（大小写不敏感）时，值统一替换为 ***
_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "pwd",
    "token",
    "secret",
    "authorization",
    "cookie",
    "credential",
    "api_key",
    "apikey",
    "private_key",
    "ssh_key",
    "session",
    "otp",
)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_MASK = "***"


def sanitize_text(value: str | None, max_length: int) -> str:
    """去除控制字符并截断，保证写入日志表的字符串安全且不超长。"""
    cleaned = _CONTROL_CHARS_RE.sub("", value or "").strip()
    return cleaned[:max_length]


def is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def mask_sensitive(data: Any) -> Any:
    """递归脱敏字典/列表；键名命中敏感规则时值替换为 ***。"""
    if isinstance(data, dict):
        return {
            key: _MASK if is_sensitive_key(str(key)) else mask_sensitive(value)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [mask_sensitive(item) for item in data]
    return data


def mask_query_string(query_string: str) -> str:
    """解析查询串并脱敏敏感参数，保持参数顺序且让 *** 在日志中可读。"""
    if not query_string:
        return ""
    pairs = parse_qsl(query_string, keep_blank_values=True)
    parts = []
    for key, value in pairs:
        encoded_key = quote(key, safe="")
        if is_sensitive_key(key):
            parts.append(f"{encoded_key}={_MASK}")
        else:
            parts.append(f"{encoded_key}={quote(value, safe='')}")
    return "&".join(parts)


def build_request_summary(*, query_string: str, content_type: str, body: bytes) -> str:
    """生成请求摘要：JSON 脱敏后序列化，multipart 只记类型，其余不保存原文。"""
    base_type = content_type.split(";", 1)[0].strip().lower()
    # multipart 请求体不会被缓存（可能很大且含文件），只记录类型
    if base_type.startswith("multipart/"):
        return "multipart/form-data"
    if body:
        if base_type == "application/json" or base_type.endswith("+json"):
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return "[非 JSON 请求体]"
            serialized = json.dumps(
                mask_sensitive(parsed), ensure_ascii=False, separators=(",", ":")
            )
            return serialized[:MAX_SUMMARY_LENGTH]
        if base_type.startswith("multipart/"):
            return "multipart/form-data"
        return f"content-type: {base_type or 'unknown'}"

    if query_string:
        return f"query: {mask_query_string(query_string)}"[:MAX_SUMMARY_LENGTH]
    return "-"
