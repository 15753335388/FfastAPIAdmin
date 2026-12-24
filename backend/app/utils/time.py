"""时间工具：全项目统一以 UTC 朴素时间写入 MySQL DATETIME。"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """返回不带时区信息的 UTC 时间，匹配 MySQL DATETIME 的存储方式。"""
    return datetime.now(UTC).replace(tzinfo=None)
