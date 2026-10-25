from datetime import datetime, time, timedelta, timezone
from enum import Enum
from zoneinfo import ZoneInfo

from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from database.repository import ScheduleType


class RestoreAction(Enum):
    SCHEDULE = "schedule"
    SEND_NOW = "send_now"
    MISSED = "missed"


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def format_time_of_day(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def parse_time_of_day(value: str) -> time:
    """Parse the stored 'HH:MM' value."""
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def compute_run_at(day_of_week: int, time_of_day: time, now: datetime, tz: ZoneInfo) -> datetime:

    _require_aware(now, "now")
    if not 0 <= day_of_week <= 6:
        raise ValueError("day_of_week must be in 0..6")
    local_now = now.astimezone(tz)
    days_ahead = (day_of_week - local_now.weekday()) % 7
    for extra_weeks in (0, 1):
        day = local_now.date() + timedelta(days=days_ahead + 7 * extra_weeks)

        candidate = datetime.combine(day, time_of_day, tzinfo=tz).astimezone(timezone.utc).astimezone(tz)
        if candidate > local_now:
            return candidate
    raise AssertionError("unreachable: a candidate one week ahead is always in the future")


def classify_restore(run_at: datetime, now: datetime, grace_seconds: int) -> RestoreAction:
    _require_aware(run_at, "run_at")
    _require_aware(now, "now")
    if run_at > now:
        return RestoreAction.SCHEDULE
    if now - run_at <= timedelta(seconds=grace_seconds):
        return RestoreAction.SEND_NOW
    return RestoreAction.MISSED


def build_trigger(
    schedule_type: ScheduleType,
    day_of_week: int,
    time_of_day: str,
    run_at: datetime | None,
    tz: ZoneInfo,
) -> BaseTrigger:
    if schedule_type is ScheduleType.WEEKLY:
        parsed = parse_time_of_day(time_of_day)
        return CronTrigger(day_of_week=day_of_week, hour=parsed.hour, minute=parsed.minute, timezone=tz)
    if run_at is None:
        raise ValueError("run_at is required for one-time polls")
    _require_aware(run_at, "run_at")
    return DateTrigger(run_date=run_at, timezone=tz)
