from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from database.repository import ScheduleType
from services.scheduling import (
    RestoreAction,
    build_trigger,
    classify_restore,
    compute_run_at,
    format_time_of_day,
    parse_time_of_day,
)

KYIV = ZoneInfo("Europe/Kyiv")
MON, TUE, WED, THU, SUN = 0, 1, 2, 3, 6


def kyiv(*args: int) -> datetime:
    return datetime(*args, tzinfo=KYIV)


class TestComputeRunAt:
    def test_today_before_time(self) -> None:
        now = kyiv(2026, 10, 21, 10, 0)  # Wednesday
        assert compute_run_at(WED, time(18, 30), now, KYIV) == kyiv(2026, 10, 21, 18, 30)

    def test_today_after_time_goes_to_next_week(self) -> None:
        now = kyiv(2026, 10, 21, 19, 0)
        assert compute_run_at(WED, time(18, 30), now, KYIV) == kyiv(2026, 10, 28, 18, 30)

    def test_exactly_now_goes_to_next_week(self) -> None:
        now = kyiv(2026, 10, 21, 18, 30)
        assert compute_run_at(WED, time(18, 30), now, KYIV) == kyiv(2026, 10, 28, 18, 30)

    def test_later_day_this_week(self) -> None:
        now = kyiv(2026, 10, 21, 10, 0)
        assert compute_run_at(THU, time(9, 0), now, KYIV) == kyiv(2026, 10, 22, 9, 0)

    def test_earlier_day_wraps_to_next_week(self) -> None:
        now = kyiv(2026, 10, 21, 10, 0)
        assert compute_run_at(MON, time(9, 0), now, KYIV) == kyiv(2026, 10, 26, 9, 0)

    def test_now_in_other_timezone_is_converted(self) -> None:
        # 23:30 UTC on Tuesday is already 02:30 Wednesday in Kyiv (UTC+3 in summer).
        now = datetime(2026, 7, 14, 23, 30, tzinfo=timezone.utc)
        assert compute_run_at(WED, time(10, 0), now, KYIV) == kyiv(2026, 7, 15, 10, 0)

    def test_across_spring_dst(self) -> None:
        # Kyiv switches to summer time on 2026-03-29 (UTC+2 -> UTC+3).
        now = kyiv(2026, 3, 25, 12, 0)
        run_at = compute_run_at(MON, time(10, 0), now, KYIV)
        assert run_at == kyiv(2026, 3, 30, 10, 0)
        assert run_at.utcoffset() == timedelta(hours=3)
        assert run_at.astimezone(timezone.utc).hour == 7

    def test_across_autumn_dst(self) -> None:
        # Kyiv switches to winter time on 2026-10-25 (UTC+3 -> UTC+2).
        now = kyiv(2026, 10, 22, 12, 0)
        run_at = compute_run_at(MON, time(10, 0), now, KYIV)
        assert run_at == kyiv(2026, 10, 26, 10, 0)
        assert run_at.utcoffset() == timedelta(hours=2)
        assert run_at.astimezone(timezone.utc).hour == 8

    def test_nonexistent_time_is_shifted_forward(self) -> None:
        now = kyiv(2026, 3, 28, 12, 0)
        run_at = compute_run_at(SUN, time(3, 30), now, KYIV)
        assert run_at.astimezone(timezone.utc) == datetime(2026, 3, 29, 1, 30, tzinfo=timezone.utc)
        assert (run_at.hour, run_at.minute) == (4, 30)

    def test_naive_now_rejected(self) -> None:
        with pytest.raises(ValueError):
            compute_run_at(MON, time(10, 0), datetime(2026, 10, 21, 10, 0), KYIV)

    def test_result_is_aware_and_in_future(self) -> None:
        now = kyiv(2026, 10, 21, 10, 0)
        for day in range(7):
            run_at = compute_run_at(day, time(10, 0), now, KYIV)
            assert run_at.tzinfo is not None
            assert now < run_at <= now + timedelta(days=7)
            assert run_at.weekday() == day


class TestClassifyRestore:
    now = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)

    def test_future(self) -> None:
        assert classify_restore(self.now + timedelta(seconds=1), self.now, 300) is RestoreAction.SCHEDULE

    def test_exactly_now_is_within_grace(self) -> None:
        assert classify_restore(self.now, self.now, 300) is RestoreAction.SEND_NOW

    def test_within_grace(self) -> None:
        assert classify_restore(self.now - timedelta(seconds=300), self.now, 300) is RestoreAction.SEND_NOW

    def test_missed(self) -> None:
        assert classify_restore(self.now - timedelta(seconds=301), self.now, 300) is RestoreAction.MISSED

    def test_compares_across_timezones(self) -> None:
        run_at = kyiv(2026, 10, 21, 15, 2)  # 12:02 UTC
        assert classify_restore(run_at, self.now, 300) is RestoreAction.SCHEDULE


class TestTriggers:
    def test_weekly_cron_keeps_local_hour_across_dst(self) -> None:
        trigger = build_trigger(ScheduleType.WEEKLY, MON, "10:00", None, KYIV)
        assert isinstance(trigger, CronTrigger)
        before = trigger.get_next_fire_time(None, kyiv(2026, 10, 19, 12, 0))
        after = trigger.get_next_fire_time(None, kyiv(2026, 10, 26, 12, 0))
        assert before == kyiv(2026, 10, 26, 10, 0)
        assert after == kyiv(2026, 11, 2, 10, 0)
        assert before.astimezone(KYIV).hour == after.astimezone(KYIV).hour == 10

    def test_once_date_trigger(self) -> None:
        run_at = kyiv(2026, 10, 28, 18, 30)
        trigger = build_trigger(ScheduleType.ONCE, WED, "18:30", run_at, KYIV)
        assert isinstance(trigger, DateTrigger)
        assert trigger.get_next_fire_time(None, kyiv(2026, 10, 21, 0, 0)) == run_at

    def test_once_requires_run_at(self) -> None:
        with pytest.raises(ValueError):
            build_trigger(ScheduleType.ONCE, WED, "18:30", None, KYIV)


def test_time_of_day_roundtrip() -> None:
    assert format_time_of_day(time(7, 5)) == "07:05"
    assert parse_time_of_day("07:05") == time(7, 5)
