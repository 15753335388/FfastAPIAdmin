"""文件名清理、存储 key 生成与类型判断的纯函数。

安全边界：原始文件名只用于展示和下载头，绝不参与存储路径；存储 key 完全由
服务端生成并符合固定正则，客户端无法通过文件名影响落盘位置。
"""

import re
import unicodedata
from collections.abc import Sequence
from datetime import datetime
from uuid import uuid4

from app.utils.time import utcnow

MAX_ORIGINAL_NAME_LENGTH = 255

_STORAGE_KEY_PATTERN = re.compile(r"^\d{4}/\d{2}/\d{2}/[0-9a-f]{32}\.[a-z0-9]{1,10}$")
_CONTROL_CHARS_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

_EXTENSION_CONTENT_TYPES: dict[str, str] = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "pdf": "application/pdf",
    "txt": "text/plain",
    "csv": "text/csv",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "zip": "application/zip",
}


def sanitize_original_name(raw: str | None) -> str:
    """清理展示用文件名：取 basename、去控制字符、Unicode 规范化并限制长度。"""
    name = unicodedata.normalize("NFC", raw or "")
    # 同时兼容 Windows 与 POSIX 分隔符，防止 "../../evil.txt" 一类输入
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _CONTROL_CHARS_PATTERN.sub("", name).strip()
    if not name or name in {".", ".."}:
        return "file"
    if len(name) > MAX_ORIGINAL_NAME_LENGTH:
        stem, dot, suffix = name.rpartition(".")
        if dot and 0 < len(suffix) <= 16:
            keep = MAX_ORIGINAL_NAME_LENGTH - len(suffix) - 1
            name = f"{stem[:keep]}.{suffix}"
        else:
            name = name[:MAX_ORIGINAL_NAME_LENGTH]
    return name


def extension_of(name: str) -> str:
    """取最后一段扩展名并转小写；没有扩展名返回空字符串。"""
    stem, dot, suffix = name.rpartition(".")
    if not dot or not stem or not suffix:
        return ""
    return suffix.lower()


def build_storage_key(ext: str, now: datetime | None = None) -> tuple[str, str]:
    """生成 (stored_name, storage_key)，格式 YYYY/MM/DD/<uuid>.<ext>。"""
    moment = now or utcnow()
    stored_name = f"{uuid4().hex}.{ext}" if ext else uuid4().hex
    key = f"{moment:%Y/%m/%d}/{stored_name}"
    return stored_name, key


def validate_storage_key(key: str) -> None:
    """拒绝不符合服务端命名规则的 key，作为路径穿越防护的第一道校验。"""
    if not _STORAGE_KEY_PATTERN.fullmatch(key):
        raise ValueError("非法的存储 key")


def content_type_for(ext: str) -> str:
    """由扩展名推导 MIME 类型，不信任客户端上报的 Content-Type。"""
    return _EXTENSION_CONTENT_TYPES.get(ext.lower(), "application/octet-stream")


def is_previewable(content_type: str, inline_extensions: Sequence[str]) -> bool:
    """判断该 MIME 是否属于允许内联预览的类型白名单。"""
    allowed_types = {content_type_for(ext) for ext in inline_extensions}
    return content_type in allowed_types
