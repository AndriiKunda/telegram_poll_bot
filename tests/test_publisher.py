"""Publishing and restore logic against a fake Bot (no network)."""

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramMigrateToChat, TelegramRetryAfter
from aiogram.methods import SendPoll

from config import Settings
from database import AdminRepository, GroupRepository, GroupStatus, NewPoll, PollRepository, PollStatus, ScheduleType
from services.access import AccessService
from services.publisher import publish_poll
from services.scheduler import MISSED_ERROR, PollScheduler, job_id
from tests.conftest import GROUP_A, GROUP_B

OWNERS = frozenset({111, 222})
METHOD = SendPoll(chat_id=GROUP_A, question="Q?", options=["A", "B"])


class FakeBot:
    def __init__(self, errors: dict[int, list[Exception]] | None = None) -> None:
        self.errors = {chat_id: list(items) for chat_id, items in (errors or {}).items()}
        self.polls: list[dict[str, Any]] = []
        self.messages: list[tuple[int, str]] = []

    async def send_poll(self, **kwargs: Any) -> Any:
        pending = self.errors.get(kwargs["chat_id"])
        if pending:
            raise pending.pop(0)
        self.polls.append(kwargs)
        return SimpleNamespace(chat=SimpleNamespace(id=kwargs["chat_id"]), message_id=len(self.polls))

    async def send_message(self, chat_id: int, text: str) -> None:
        self.messages.append((chat_id, text))


def forbidden() -> TelegramForbiddenError:
    return TelegramForbiddenError(method=METHOD, message="Forbidden: bot was kicked from the group chat")


@pytest.fixture
def access(admins: AdminRepository) -> AccessService:
    return AccessService(OWNERS, admins)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, bot_token="1:x", owner_ids="111,222", misfire_grace_seconds=300)  # type: ignore[call-arg]


async def add_poll(
    repo: PollRepository,
    schedule_type: ScheduleType,
    run_at: datetime | None = None,
    targets: tuple[int, ...] = (GROUP_A,),
) -> int:
    return await repo.create_poll(
        NewPoll(
            target_chat_ids=list(targets),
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


async def publish(bot: FakeBot, repo: PollRepository, groups: GroupRepository, access: AccessService, poll_id: int) -> None:
    await publish_poll(bot, repo, groups, access, poll_id)  # type: ignore[arg-type]


def test_owner_ids_parsed(settings: Settings) -> None:
    assert settings.owner_ids == OWNERS


async def test_once_to_two_groups(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc), (GROUP_A, GROUP_B))
    await publish(bot, repo, groups, access, poll_id)
    assert [p["chat_id"] for p in bot.polls] == [GROUP_A, GROUP_B]
    assert bot.polls[0] == {
        "chat_id": GROUP_A, "question": "Q?", "options": ["A", "B"],
        "is_anonymous": False, "allows_multiple_answers": True,
    }
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.DONE and poll.last_error is None
    assert await repo.count_sends(poll_id) == 2
    assert bot.messages == []


async def test_weekly_stays_active(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await publish(bot, repo, groups, access, poll_id)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.ACTIVE


async def test_cancelled_is_not_sent(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await repo.update_status(poll_id, PollStatus.CANCELLED)
    await publish(bot, repo, groups, access, poll_id)
    assert bot.polls == []


async def test_partial_failure(
    repo: PollRepository, groups: GroupRepository, admins: AdminRepository, access: AccessService
) -> None:
    await admins.add_admin(333, "Адмін", 111, datetime.now(timezone.utc))
    bot = FakeBot(errors={GROUP_B: [forbidden()]})
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc), (GROUP_A, GROUP_B))
    await publish(bot, repo, groups, access, poll_id)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.DONE
    assert poll.last_error is not None and "Група Б" in poll.last_error and "kicked" in poll.last_error
    assert "Група А" not in poll.last_error
    assert {chat_id for chat_id, _ in bot.messages} == {111, 222, 333}
    assert all(f"#{poll_id}" in text for _, text in bot.messages)


async def test_all_failed_once(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    bot = FakeBot(errors={GROUP_A: [forbidden()]})
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc))
    await publish(bot, repo, groups, access, poll_id)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.FAILED


async def test_weekly_error_stays_active(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    bot = FakeBot(errors={GROUP_A: [forbidden()]})
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await publish(bot, repo, groups, access, poll_id)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.ACTIVE and poll.last_error is not None
    assert len(bot.messages) == 2


async def test_inactive_group_skipped(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    bot = FakeBot()
    poll_id = await add_poll(repo, ScheduleType.WEEKLY, targets=(GROUP_A, GROUP_B))
    await groups.set_status(GROUP_B, GroupStatus.REMOVED)
    await publish(bot, repo, groups, access, poll_id)
    assert [p["chat_id"] for p in bot.polls] == [GROUP_A]
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.last_error is not None and "Група Б" in poll.last_error


async def test_error_cleared_after_clean_run(
    repo: PollRepository, groups: GroupRepository, access: AccessService
) -> None:
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await publish(FakeBot(errors={GROUP_A: [forbidden()]}), repo, groups, access, poll_id)
    await publish(FakeBot(), repo, groups, access, poll_id)
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.last_error is None


async def test_migration_followed(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    new_id = -1004444444444
    bot = FakeBot(errors={GROUP_B: [TelegramMigrateToChat(method=METHOD, message="migrated", migrate_to_chat_id=new_id)]})
    poll_id = await add_poll(repo, ScheduleType.WEEKLY, targets=(GROUP_B,))
    await publish(bot, repo, groups, access, poll_id)
    assert [p["chat_id"] for p in bot.polls] == [new_id]
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.target_chat_ids == [new_id] and poll.last_error is None


async def test_retry_after_retries_once(repo: PollRepository, groups: GroupRepository, access: AccessService) -> None:
    retry = TelegramRetryAfter(method=METHOD, message="Too Many Requests", retry_after=0)
    bot = FakeBot(errors={GROUP_A: [retry]})
    poll_id = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc))
    await publish(bot, repo, groups, access, poll_id)
    poll = await repo.get_poll(poll_id)
    assert len(bot.polls) == 1 and poll is not None and poll.status is PollStatus.DONE


async def test_unexpected_error_does_not_raise(groups: GroupRepository, access: AccessService) -> None:
    class BrokenRepo:
        async def get_poll(self, poll_id: int) -> None:
            raise RuntimeError("db is gone")

    await publish_poll(FakeBot(), BrokenRepo(), groups, access, 1)  # type: ignore[arg-type]


async def test_restore_jobs(
    repo: PollRepository, groups: GroupRepository, access: AccessService, settings: Settings
) -> None:
    now = datetime.now(timezone.utc)
    weekly = await add_poll(repo, ScheduleType.WEEKLY)
    future = await add_poll(repo, ScheduleType.ONCE, now + timedelta(hours=1))
    in_grace = await add_poll(repo, ScheduleType.ONCE, now - timedelta(seconds=60))
    missed = await add_poll(repo, ScheduleType.ONCE, now - timedelta(hours=1))
    cancelled = await add_poll(repo, ScheduleType.WEEKLY)
    await repo.update_status(cancelled, PollStatus.CANCELLED)

    bot = FakeBot()
    scheduler = PollScheduler(bot, repo, groups, access, settings)  # type: ignore[arg-type]
    scheduler.start()
    try:
        await scheduler.restore_jobs(now)
        weekly_next = scheduler.next_run_time(weekly)
        assert weekly_next is not None and weekly_next.weekday() == 2
        assert (weekly_next.hour, weekly_next.minute) == (18, 30)
        assert scheduler.next_run_time(future) == now + timedelta(hours=1)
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
        assert len(bot.messages) == 2
        assert len(bot.polls) == 1

        scheduler.remove_poll_job(weekly)
        scheduler.remove_poll_job(weekly)
        assert scheduler.next_run_time(weekly) is None
    finally:
        scheduler.shutdown()
