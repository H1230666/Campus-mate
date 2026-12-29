"""邀约时间使用 UTC，数据库中的无时区时间也按 UTC 解释。"""

from datetime import UTC, datetime


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def has_started(start_time: datetime, now: datetime) -> bool:
    return as_utc(start_time) <= as_utc(now)
