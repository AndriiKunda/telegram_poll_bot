"""Poll card in /list: details view, pause and resume."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, create_autospec

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageText
from aiogram.types import InlineKeyboardMarkup, Message

import texts
from config import Settings
from database import AdminRepository, GroupRepository, PollRepository, PollStatus, ScheduleType, connect
from database.db import SCHEMA_V1, SCHEMA_V2
from handlers.admin_menu import cb_cancel_poll, cb_poll_card
from keyboards.inline import CancelPollCb, PollCardCb, poll_card_kb
from services.access import AccessService
from services.publisher import publish_poll
from services.scheduler import PollScheduler
from tests.conftest import NOW
from tests.test_publisher import FakeBot, add_poll


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, bot_token="1:x", owner_ids="111")  # type: ignore[call-arg]


@pytest.fixture
async def scheduler(repo: PollRepository, groups: GroupRepository, admins: AdminRepository, settings: Settings) -> Any:
    access = AccessService(settings.owner_ids, admins)
    instance = PollScheduler(FakeBot(), repo, groups, access, settings)  # type: ignore[arg-type]
    instance.start()
    yield instance
    instance.shutdown()


@pytest.fixture
def press(repo: PollRepository, groups: GroupRepository, settings: Settings, scheduler: PollScheduler) -> Any:
    async def _press(data: PollCardCb | CancelPollCb, message: Any = None) -> Any:
        message = message or fake_message()
        callback = SimpleNamespace(message=message, answer=AsyncMock())
        handler = cb_poll_card if isinstance(data, PollCardCb) else cb_cancel_poll
        await handler(callback, data, repo=repo, groups=groups, settings=settings, poll_scheduler=scheduler)  # type: ignore[arg-type]
        return callback

    return _press


def fake_message() -> Any:
    message = create_autospec(Message, instance=True, text="card")
    message.edit_text = AsyncMock()
    message.edit_reply_markup = AsyncMock()
    return message


def labels(markup: InlineKeyboardMarkup) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row]


async def test_migration_from_v2_keeps_polls(tmp_path: Path) -> None:
    path = tmp_path / "v2.db"
    old = sqlite3.connect(path)
    old.executescript(SCHEMA_V1 + SCHEMA_V2)
    old.execute("ALTER TABLE polls DROP COLUMN target_chat_id")
    old.execute("INSERT INTO groups VALUES (-5, 'G', 'active', NULL, ?)", (NOW.isoformat(),))
    old.execute(
        "INSERT INTO polls (question, options, schedule_type, day_of_week, time_of_day, created_by, created_at)"
        " VALUES ('Q', '[\"a\", \"b\"]', 'weekly', 6, '15:00', 1, ?)",
        (NOW.isoformat(),),
    )
    old.execute("INSERT INTO poll_groups VALUES (1, -5)")
    old.execute("PRAGMA user_version = 2")
    old.commit()
    old.close()

    conn = await connect(str(path))
    polls = await PollRepository(conn).list_active()
    await conn.close()
    assert [(poll.question, poll.target_chat_ids, poll.is_paused) for poll in polls] == [("Q", [-5], False)]


async def test_only_active_weekly_can_be_paused(repo: PollRepository, groups: GroupRepository) -> None:
    once = await add_poll(repo, ScheduleType.ONCE, datetime.now(timezone.utc) + timedelta(hours=1))
    cancelled = await add_poll(repo, ScheduleType.WEEKLY)
    await repo.update_status(cancelled, PollStatus.CANCELLED)
    assert not await repo.set_paused(once, True)
    assert not await repo.set_paused(cancelled, True)
    poll = await repo.get_poll(once)
    assert poll is not None
    assert labels(poll_card_kb(poll)) == [texts.BTN_DETAILS, texts.BTN_EDIT, texts.BTN_COPY, texts.BTN_CANCEL_POLL, texts.BTN_BACK_TO_LIST]


async def test_details_show_options_and_next_run(repo: PollRepository, press: Any, scheduler: PollScheduler) -> None:
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    scheduler.add_poll_job(poll)
    callback = await press(PollCardCb(poll_id=poll_id, action="show", expanded=True))
    call = callback.message.edit_text.await_args
    assert "1. A" in call.args[0] and "2. B" in call.args[0]
    assert "Наступна відправка: Ср, " in call.args[0] and "18:30" in call.args[0]
    assert labels(call.kwargs["reply_markup"]) == [texts.BTN_BRIEF, texts.BTN_PAUSE, texts.BTN_EDIT, texts.BTN_COPY, texts.BTN_CANCEL_POLL, texts.BTN_BACK_TO_LIST]


async def test_pause_and_resume(
    repo: PollRepository, groups: GroupRepository, admins: AdminRepository, press: Any, scheduler: PollScheduler
) -> None:
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await scheduler.restore_jobs()
    assert scheduler.next_run_time(poll_id) is not None

    callback = await press(PollCardCb(poll_id=poll_id, action="pause", expanded=False))
    assert scheduler.next_run_time(poll_id) is None
    assert texts.POLL_PAUSED in callback.message.edit_text.await_args.args[0]
    assert [poll.id for poll in await repo.list_active()] == [poll_id]

    # Neither a restart nor a leftover job sends a paused poll.
    await scheduler.restore_jobs()
    assert scheduler.next_run_time(poll_id) is None
    bot = FakeBot()
    await publish_poll(bot, repo, groups, AccessService(frozenset({111}), admins), poll_id)  # type: ignore[arg-type]
    assert bot.polls == []

    callback = await press(PollCardCb(poll_id=poll_id, action="resume", expanded=False))
    next_run = scheduler.next_run_time(poll_id)
    assert next_run is not None and next_run > datetime.now(timezone.utc)
    assert texts.POLL_PAUSED not in callback.message.edit_text.await_args.args[0]


async def test_button_on_cancelled_poll(repo: PollRepository, groups: GroupRepository, press: Any, scheduler: PollScheduler) -> None:
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    await repo.update_status(poll_id, PollStatus.CANCELLED)
    callback = await press(PollCardCb(poll_id=poll_id, action="resume", expanded=False))
    callback.answer.assert_awaited_once_with(texts.POLL_NOT_ACTIVE)
    assert scheduler.next_run_time(poll_id) is None


async def test_double_tap_is_ignored(repo: PollRepository, groups: GroupRepository, press: Any) -> None:
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    message = fake_message()
    message.edit_text.side_effect = TelegramBadRequest(
        method=EditMessageText(text="x"), message="Bad Request: message is not modified: same content"
    )
    callback = await press(PollCardCb(poll_id=poll_id, action="show", expanded=True), message)
    callback.answer.assert_awaited_once()


async def test_declined_cancel_restores_card_buttons(repo: PollRepository, groups: GroupRepository, press: Any) -> None:
    poll_id = await add_poll(repo, ScheduleType.WEEKLY)
    callback = await press(CancelPollCb(poll_id=poll_id, step="no"))
    markup = callback.message.edit_text.await_args.kwargs["reply_markup"]
    assert labels(markup) == [texts.BTN_DETAILS, texts.BTN_PAUSE, texts.BTN_EDIT, texts.BTN_COPY, texts.BTN_CANCEL_POLL, texts.BTN_BACK_TO_LIST]
