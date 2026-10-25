"""Publishing and restore logic against a fake Bot (no network)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import SendPoll

from config import Settings
from database import NewPoll, PollRepository, PollStatus, ScheduleType, connect
from services.publisher import publish_poll
from services.scheduler import MISSED_ERROR, PollScheduler, job_id

GROUP_ID = -1001234567890
ADMINS = frozenset({111, 222})


class FakeBot:
    def __init__(self, errors: list[Exception] | None = None) -> None:
        self.errors = list(errors or [])
        self.polls: list[dict[str, Any]] = []
        self.messages: list[tuple[int, str]] = []

    async def send_poll(self, **kwargs: Any) -> Any:
        if self.errors:
            raise self.errors.pop(0)
        self.polls.append(kwargs)
        return SimpleNamespace(chat=SimpleNamespace(id=kwargs["chat_id"]), message_id=len(self.polls))

    async def send_message(self, chat_id: int, text: str) -> None:
        self.messages.append((chat_id, text))


@pytest.fixture
async def repo(tmp_path: Path) -> AsyncIterator[PollRepository]:
    conn = await connect(str(tmp_path / "bot.db"))
    yield PollRepository(conn)
    await conn.close()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        bot_token="1:x",
        admin_ids="111,222",
        group_id=GROUP_ID,
        misfire_grace_seconds=300,
    )


async def add_poll(repo: PollRepository, schedule_type: ScheduleType, run_at: datetime | None = None) -> int:
    return await repo.create_poll(
        NewPoll(
            target_chat_id=GROUP_ID,
            question="Q?",
            options=["A", "B"],
            is_anonymous=False,
            allows_multiple_answers=True,
            schedule_type=schedule_type,
            day_of_week=2,
            time_of_day="18:30",
            run_at=run_at,
            created_by=111,
        ),
        datetime.now(timezone.utc),
    )


def forbidden() -> TelegramForbiddenError:
    return TelegramForbiddenError(method=SendPoll(chat_id=GROUP_ID, question="Q?", options=["A", "B"]),
                                  message="Forbidden: bot was kicked from the group chat")


def test_admin_ids_parsed(settings: Settings) -> None:
    assert settings.admin_ids == ADMINS


async def test_once_success(repo: PollRepository) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc))
    await publish_poll(bot, repo, ADMINS, poll_id)  # type: ignore[arg-type]
    assert bot.polls == [
        {"chat_id": GROUP_ID, "question": "Q?", "options": ["A", "B"], "is_anonymous": False,
         "allows_multiple_answers": True}
    ]
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.DONE and poll.last_sent_at is not None
    assert await repo.count_sends(poll_id) == 1


async def test_weekly_success_stays_active(repo: PollRepository) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await publish_poll(bot, repo, ADMINS, poll_id)  # type: ignore[arg-type]
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.ACTIVE


async def test_cancelled_is_not_sent(repo: PollRepository) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await repo.update_status(poll_id, PollStatus.CANCELLED)
    await publish_poll(bot, repo, ADMINS, poll_id)  # type: ignore[arg-type]
    assert bot.polls == []


async def test_once_error_marks_failed_and_notifies(repo: PollRepository) -> None:
    bot = FakeBot(errors=[forbidden()])
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc))
    await publish_poll(bot, repo, ADMINS, poll_id)  # type: ignore[arg-type]
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.FAILED
    assert poll.last_error is not None and "kicked" in poll.last_error
    assert {chat_id for chat_id, _ in bot.messages} == ADMINS
    assert all(f"#{poll_id}" in text for _, text in bot.messages)


async def test_weekly_error_stays_active(repo: PollRepository) -> None:
    bot = FakeBot(errors=[forbidden()])
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await publish_poll(bot, repo, ADMINS, poll_id)  # type: ignore[arg-type]
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.ACTIVE and poll.last_error is not None
    assert len(bot.messages) == 2


async def test_retry_after_retries_once(repo: PollRepository) -> None:
    retry = TelegramRetryAfter(method=SendPoll(chat_id=GROUP_ID, question="Q?", options=["A", "B"]),
                               message="Too Many Requests", retry_after=0)
    bot = FakeBot(errors=[retry])
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc))
    await publish_poll(bot, repo, ADMINS, poll_id)  # type: ignore[arg-type]
    poll = await repo.get_poll(poll_id)
    assert len(bot.polls) == 1 and poll is not None and poll.status is PollStatus.DONE


async def test_unexpected_error_does_not_raise(repo: PollRepository) -> None:
    class BrokenRepo:
        async def get_poll(self, poll_id: int) -> None:
            raise RuntimeError("db is gone")

    await publish_poll(FakeBot(), BrokenRepo(), ADMINS, 1)  # type: ignore[arg-type]


async def test_restore_jobs(repo: PollRepository, settings: Settings) -> None:
    now = datetime.now(timezone.utc)
    weekly = await add_poll(repo, ScheduleType.WEEKLY)
    future = await add_poll(repo, ScheduleType.ONCE, now + timedelta(hours=1))
    in_grace = await add_poll(repo, ScheduleType.ONCE, now - timedelta(seconds=60))
    missed = await add_poll(repo, ScheduleType.ONCE, now - timedelta(hours=1))
    cancelled = await add_poll(repo, ScheduleType.WEEKLY)
    await repo.update_status(cancelled, PollStatus.CANCELLED)

    bot = FakeBot()
    scheduler = PollScheduler(bot, repo, settings)  # type: ignore[arg-type]
    scheduler.start()
    try:
        await scheduler.restore_jobs(now)
        weekly_next = scheduler.next_run_time(weekly)
        assert weekly_next is not None and weekly_next.weekday() == 2
        assert (weekly_next.hour, weekly_next.minute) == (18, 30)
        assert scheduler.next_run_time(future) == now + timedelta(hours=1)
        # within grace: sent right away by an immediate job
        for _ in range(100):
            in_grace_poll = await repo.get_poll(in_grace)
            assert in_grace_poll is not None
            if in_grace_poll.status is PollStatus.DONE:
                break
            await asyncio.sleep(0.02)
        assert in_grace_poll.status is PollStatus.DONE
        assert scheduler._scheduler.get_job(job_id(in_grace)) is None
        assert scheduler.next_run_time(missed) is None
        assert scheduler.next_run_time(cancelled) is None

        missed_poll = await repo.get_poll(missed)
        assert missed_poll is not None and missed_poll.status is PollStatus.FAILED
        assert missed_poll.last_error == MISSED_ERROR
        assert len(bot.messages) == 2  # missed poll notified to both admins
        assert len(bot.polls) == 1

        scheduler.remove_poll_job(weekly)
        scheduler.remove_poll_job(weekly)  # JobLookupError is ignored
        assert scheduler.next_run_time(weekly) is None
    finally:
        scheduler.shutdown()
