import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from database import GroupRepository, GroupStatus, NewPoll, PollRepository, PollStatus, ScheduleType, connect
from database.db import SCHEMA_V1
from tests.conftest import GROUP_A, GROUP_B, NOW

KYIV = ZoneInfo("Europe/Kyiv")


def make_poll(**overrides: object) -> NewPoll:
    fields: dict[str, object] = {
        "target_chat_ids": [GROUP_A],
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
    second = await connect(path)
    async with second.execute("SELECT name FROM sqlite_master WHERE type = 'table'") as cursor:
        tables = {row[0] for row in await cursor.fetchall()}
    async with second.execute("PRAGMA user_version") as cursor:
        version = (await cursor.fetchone())[0]
    async with second.execute("PRAGMA table_info(polls)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    await second.close()
    assert {"polls", "poll_sends", "groups", "poll_groups", "admins", "invites"} <= tables
    assert version == 3
    assert "is_paused" in columns
    assert "target_chat_id" not in columns


async def test_migration_from_v1(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(SCHEMA_V1)
    for chat_id in (-5587389420, -5587389420, -1009):
        old.execute(
            "INSERT INTO polls (target_chat_id, question, options, schedule_type, day_of_week, time_of_day,"
            " created_by, created_at) VALUES (?, 'Q', ?, 'weekly', 6, '15:00', 1, ?)",
            (chat_id, json.dumps(["a", "b"]), NOW.isoformat()),
        )
    old.commit()
    old.close()

    conn = await connect(str(path))
    repo = PollRepository(conn)
    groups = GroupRepository(conn)
    polls = await repo.list_active()
    migrated_groups = await groups.list()
    await conn.close()

    assert [poll.target_chat_ids for poll in polls] == [[-5587389420], [-5587389420], [-1009]]
    assert {group.chat_id for group in migrated_groups} == {-5587389420, -1009}
    assert not any(poll.is_paused for poll in polls)
    assert all(group.status is GroupStatus.ACTIVE and group.title == "" for group in migrated_groups)


async def test_create_and_get_roundtrip(repo: PollRepository, groups: GroupRepository) -> None:
    new = make_poll(is_anonymous=False, allows_multiple_answers=True, target_chat_ids=[GROUP_B, GROUP_A])
    poll_id = await repo.create_poll(new, NOW)
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    assert poll.id == poll_id
    assert poll.target_chat_ids == [GROUP_B, GROUP_A]
    assert poll.question == new.question
    assert poll.options == new.options
    assert poll.is_anonymous is False
    assert poll.allows_multiple_answers is True
    assert poll.schedule_type is ScheduleType.ONCE
    assert poll.day_of_week == 5
    assert poll.time_of_day == "18:30"
    assert poll.run_at == new.run_at
    assert poll.status is PollStatus.ACTIVE
    assert poll.created_at == NOW
    assert poll.last_sent_at is None and poll.last_error is None


async def test_duplicate_targets_collapsed(repo: PollRepository, groups: GroupRepository) -> None:
    poll_id = await repo.create_poll(make_poll(target_chat_ids=[GROUP_A, GROUP_A]), NOW)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.target_chat_ids == [GROUP_A]


async def test_poll_needs_a_group(repo: PollRepository) -> None:
    with pytest.raises(ValueError):
        await repo.create_poll(make_poll(target_chat_ids=[]), NOW)


async def test_unknown_group_rejected(repo: PollRepository) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await repo.create_poll(make_poll(target_chat_ids=[-42]), NOW)


async def test_get_missing(repo: PollRepository) -> None:
    assert await repo.get_poll(999) is None


async def test_naive_datetime_rejected(repo: PollRepository, groups: GroupRepository) -> None:
    with pytest.raises(ValueError):
        await repo.create_poll(make_poll(run_at=datetime(2026, 10, 24, 18, 30)), NOW)


async def test_list_active(repo: PollRepository, groups: GroupRepository) -> None:
    first = await repo.create_poll(make_poll(), NOW)
    second = await repo.create_poll(make_poll(), NOW)
    third = await repo.create_poll(make_poll(target_chat_ids=[GROUP_A, GROUP_B]), NOW)
    await repo.update_status(second, PollStatus.CANCELLED)
    active = await repo.list_active()
    assert [poll.id for poll in active] == [first, third]
    assert active[1].target_chat_ids == [GROUP_A, GROUP_B]


async def test_update_status_with_expected(repo: PollRepository, groups: GroupRepository) -> None:
    poll_id = await repo.create_poll(make_poll(), NOW)
    assert await repo.update_status(poll_id, PollStatus.CANCELLED, expected_status=PollStatus.ACTIVE)
    assert not await repo.update_status(poll_id, PollStatus.CANCELLED, expected_status=PollStatus.ACTIVE)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.CANCELLED


async def test_record_send_and_result(repo: PollRepository, groups: GroupRepository) -> None:
    poll_id = await repo.create_poll(make_poll(target_chat_ids=[GROUP_A, GROUP_B]), NOW)
    sent_at = datetime(2026, 10, 24, 15, 30, tzinfo=timezone.utc)
    await repo.record_send(poll_id, GROUP_A, 1, sent_at)
    await repo.record_send(poll_id, GROUP_B, 2, sent_at)
    await repo.record_error(poll_id, None, new_status=PollStatus.DONE)
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    assert poll.status is PollStatus.DONE
    assert poll.last_sent_at == sent_at
    assert poll.last_error is None
    assert await repo.count_sends(poll_id) == 2


async def test_record_error(repo: PollRepository, groups: GroupRepository) -> None:
    weekly = await repo.create_poll(make_poll(schedule_type=ScheduleType.WEEKLY, run_at=None), NOW)
    once = await repo.create_poll(make_poll(), NOW)
    await repo.record_error(weekly, "Forbidden: bot was kicked")
    await repo.record_error(once, "Forbidden: bot was kicked", new_status=PollStatus.FAILED)
    weekly_poll = await repo.get_poll(weekly)
    once_poll = await repo.get_poll(once)
    assert weekly_poll is not None and weekly_poll.status is PollStatus.ACTIVE
    assert weekly_poll.last_error == "Forbidden: bot was kicked"
    assert once_poll is not None and once_poll.status is PollStatus.FAILED
