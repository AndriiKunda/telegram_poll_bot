from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import aiosqlite
import pytest

from database import NewPoll, PollRepository, PollStatus, ScheduleType, connect

KYIV = ZoneInfo("Europe/Kyiv")
NOW = datetime(2026, 10, 21, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
async def conn(tmp_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    connection = await connect(str(tmp_path / "nested" / "bot.db"))
    yield connection
    await connection.close()


@pytest.fixture
def repo(conn: aiosqlite.Connection) -> PollRepository:
    return PollRepository(conn)


def make_poll(**overrides: object) -> NewPoll:
    fields: dict[str, object] = {
        "target_chat_id": -1001234567890,
        "question": "Коли зустрічаємось?",
        "options": ["Субота", "Неділя", "Ой, не знаю"],
        "is_anonymous": True,
        "allows_multiple_answers": False,
        "schedule_type": ScheduleType.ONCE,
        "day_of_week": 5,
        "time_of_day": "18:30",
        "run_at": datetime(2026, 10, 24, 18, 30, tzinfo=KYIV),
        "created_by": 111,
    }
    fields.update(overrides)
    return NewPoll(**fields)  # type: ignore[arg-type]


async def test_init_creates_tables_and_is_idempotent(tmp_path: Path) -> None:
    path = str(tmp_path / "bot.db")
    first = await connect(path)
    await first.close()
    second = await connect(path)  # second init must not fail
    async with second.execute("SELECT name FROM sqlite_master WHERE type = 'table'") as cursor:
        tables = {row[0] for row in await cursor.fetchall()}
    await second.close()
    assert {"polls", "poll_sends"} <= tables


async def test_create_and_get_roundtrip(repo: PollRepository) -> None:
    new = make_poll(is_anonymous=False, allows_multiple_answers=True)
    poll_id = await repo.create_poll(new, NOW)
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    assert poll.id == poll_id
    assert poll.question == new.question
    assert poll.options == new.options
    assert poll.is_anonymous is False
    assert poll.allows_multiple_answers is True
    assert poll.schedule_type is ScheduleType.ONCE
    assert poll.day_of_week == 5
    assert poll.time_of_day == "18:30"
    assert poll.run_at == new.run_at
    assert poll.run_at is not None and poll.run_at.tzinfo is not None
    assert poll.status is PollStatus.ACTIVE
    assert poll.created_at == NOW
    assert poll.last_sent_at is None and poll.last_error is None


async def test_weekly_without_run_at(repo: PollRepository) -> None:
    poll_id = await repo.create_poll(make_poll(schedule_type=ScheduleType.WEEKLY, run_at=None), NOW)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.run_at is None and poll.schedule_type is ScheduleType.WEEKLY


async def test_get_missing(repo: PollRepository) -> None:
    assert await repo.get_poll(999) is None


async def test_naive_datetime_rejected(repo: PollRepository) -> None:
    with pytest.raises(ValueError):
        await repo.create_poll(make_poll(run_at=datetime(2026, 10, 24, 18, 30)), NOW)


async def test_list_active(repo: PollRepository) -> None:
    first = await repo.create_poll(make_poll(), NOW)
    second = await repo.create_poll(make_poll(), NOW)
    third = await repo.create_poll(make_poll(), NOW)
    await repo.update_status(second, PollStatus.CANCELLED)
    assert [poll.id for poll in await repo.list_active()] == [first, third]


async def test_update_status_with_expected(repo: PollRepository) -> None:
    poll_id = await repo.create_poll(make_poll(), NOW)
    assert await repo.update_status(poll_id, PollStatus.CANCELLED, expected_status=PollStatus.ACTIVE)
    # second cancel is a no-op because it is no longer active
    assert not await repo.update_status(poll_id, PollStatus.CANCELLED, expected_status=PollStatus.ACTIVE)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.CANCELLED


async def test_record_send_once_marks_done(repo: PollRepository) -> None:
    poll_id = await repo.create_poll(make_poll(), NOW)
    await repo.record_error(poll_id, "temporary")
    sent_at = datetime(2026, 10, 24, 15, 30, tzinfo=timezone.utc)
    await repo.record_send(poll_id, -100, 42, sent_at, new_status=PollStatus.DONE)
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    assert poll.status is PollStatus.DONE
    assert poll.last_sent_at == sent_at
    assert poll.last_error is None
    assert await repo.count_sends(poll_id) == 1


async def test_record_send_weekly_stays_active(repo: PollRepository) -> None:
    poll_id = await repo.create_poll(make_poll(schedule_type=ScheduleType.WEEKLY, run_at=None), NOW)
    await repo.record_send(poll_id, -100, 1, NOW)
    await repo.record_send(poll_id, -100, 2, NOW)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.ACTIVE
    assert await repo.count_sends(poll_id) == 2


async def test_record_error(repo: PollRepository) -> None:
    weekly = await repo.create_poll(make_poll(schedule_type=ScheduleType.WEEKLY, run_at=None), NOW)
    once = await repo.create_poll(make_poll(), NOW)
    await repo.record_error(weekly, "Forbidden: bot was kicked")
    await repo.record_error(once, "Forbidden: bot was kicked", new_status=PollStatus.FAILED)
    weekly_poll = await repo.get_poll(weekly)
    once_poll = await repo.get_poll(once)
    assert weekly_poll is not None and weekly_poll.status is PollStatus.ACTIVE
    assert weekly_poll.last_error == "Forbidden: bot was kicked"
    assert once_poll is not None and once_poll.status is PollStatus.FAILED
