"""时间工具：全项目统一以 UTC 朴素时间写入 MySQL DATETIME。"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """返回不带时区信息的 UTC 时间，匹配 MySQL DATETIME 的存储方式。"""
    return datetime.now(UTC).replace(tzinfo=None)


def to_naive_utc(value: datetime) -> datetime:
    """把带时区的时间转换为 UTC 后去掉 tzinfo；无时区时间按 UTC 处理。"""
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)
