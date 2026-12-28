"""Editing and copying through the real routers."""

import sqlite3
from typing import Any

import pytest

import texts
from database import GroupRepository, GroupStatus, PollRepository, PollStatus, ScheduleType
from keyboards.inline import CancelPollCb, DayCb, EditStartCb, GroupPickCb
from tests.conftest import GROUP_A, GROUP_B, Client
from tests.test_poll_list import add
from tests.test_repository import make_poll


def button(sent: Any, label: str) -> str:
    """Callback data of the button whose text starts with the label."""
    return next(b.callback_data for row in sent.reply_markup.inline_keyboard for b in row if b.text.startswith(label))


async def start(client: Client, poll_id: int, is_copy: bool = False) -> Any:
    return await client.press(EditStartCb(poll_id=poll_id, is_copy=is_copy).pack())


async def test_edit_all_fields(client: Client, repo: PollRepository) -> None:
    poll_id = await add(repo, "Старе", day=0, time="10:00")
    menu = await start(client, poll_id)
    await client.press(button(menu, texts.BTN_EDIT_QUESTION))
    menu = await client.text("Нове")
    prompt = await client.press(button(menu, texts.BTN_EDIT_OPTIONS))
    assert prompt.text.endswith("a\nb")
    assert (await client.text("один")).text.startswith("Потрібно щонайменше")
    menu = await client.text("x\ny\nz")
    await client.press(button(menu, texts.BTN_EDIT_DAY))
    menu = await client.press(DayCb(day=3).pack())
    await client.press(button(menu, texts.BTN_EDIT_TIME))
    menu = await client.text("7:05")
    menu = await client.press(button(menu, "Анонімне"))
    menu = await client.press(button(menu, "Кілька відповідей"))
    await client.press(button(menu, texts.BTN_EDIT_GROUPS))
    await client.press(GroupPickCb(chat_id=GROUP_B, action="toggle").pack())
    await client.press(GroupPickCb(chat_id=GROUP_A, action="toggle").pack())
    menu = await client.press(GroupPickCb(chat_id=0, action="next").pack())

    untouched = await repo.get_poll(poll_id)
    assert untouched is not None and untouched.question == "Старе"

    saved = await client.press(button(menu, texts.BTN_SAVE))
    assert saved.text.startswith(texts.POLL_SAVED)
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    assert (poll.question, poll.options) == ("Нове", ["x", "y", "z"])
    assert (poll.day_of_week, poll.time_of_day) == (3, "07:05")
    assert (poll.is_anonymous, poll.allows_multiple_answers) == (True, False)
    assert poll.target_chat_ids == [GROUP_B]
    next_run = client.scheduler.next_run_time(poll_id)
    assert next_run is not None and (next_run.weekday(), next_run.hour, next_run.minute) == (3, 7, 5)


async def test_discard_and_cancel_keep_poll(client: Client, repo: PollRepository) -> None:
    poll_id = await add(repo, "Старе")
    for finish in ("button", "command"):
        menu = await start(client, poll_id)
        await client.press(button(menu, texts.BTN_EDIT_QUESTION))
        menu = await client.text("Нове")
        if finish == "button":
            assert (await client.press(button(menu, texts.BTN_DISCARD))).text == texts.EDIT_DISCARDED
        else:
            assert (await client.text("/cancel")).text == texts.EDIT_DISCARDED
        assert (await client.press(button(menu, texts.BTN_SAVE))).text == texts.STALE_BUTTON
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.question == "Старе"


async def test_menu_of_another_draft_is_stale(client: Client, repo: PollRepository) -> None:
    first, second = await add(repo, "Перше"), await add(repo, "Друге")
    old_menu = await start(client, first)
    await start(client, second)
    assert (await client.press(button(old_menu, texts.BTN_SAVE))).text == texts.STALE_BUTTON


async def test_paused_stays_paused_until_made_once(client: Client, repo: PollRepository) -> None:
    poll_id = await add(repo, "Q")
    await repo.set_paused(poll_id, True)
    await client.press(button(await start(client, poll_id), texts.BTN_SAVE))
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.is_paused
    assert client.scheduler.next_run_time(poll_id) is None

    menu = await client.press(button(await start(client, poll_id), "Частота"))
    await client.press(button(menu, texts.BTN_SAVE))
    poll = await repo.get_poll(poll_id)
    assert poll is not None and not poll.is_paused and poll.schedule_type is ScheduleType.ONCE
    assert client.scheduler.next_run_time(poll_id) == poll.run_at


async def test_poll_cancelled_while_editing(client: Client, repo: PollRepository) -> None:
    poll_id = await add(repo, "Q")
    menu = await start(client, poll_id)
    await client.press(CancelPollCb(poll_id=poll_id, step="yes").pack())
    await client.press(button(menu, texts.BTN_SAVE))
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.status is PollStatus.CANCELLED
    assert client.scheduler.next_run_time(poll_id) is None


async def test_copy_is_created_once(client: Client, repo: PollRepository) -> None:
    source = await add(repo, "Q", day=0)
    menu = await start(client, source, is_copy=True)
    await client.press(button(menu, texts.BTN_EDIT_DAY))
    menu = await client.press(DayCb(day=2).pack())
    assert len(await repo.list_active()) == 1
    save = button(menu, texts.BTN_CREATE_COPY)
    await client.press(save)
    await client.press(save)
    original, copy = await repo.list_active()
    assert (original.day_of_week, original.is_paused) == (0, False)
    assert (copy.question, copy.options, copy.day_of_week, copy.is_paused) == ("Q", ["a", "b"], 2, False)
    assert client.scheduler.next_run_time(copy.id) is not None


async def test_copy_of_paused_poll_is_paused(client: Client, repo: PollRepository) -> None:
    source = await add(repo, "Q")
    await repo.set_paused(source, True)
    menu = await start(client, source, is_copy=True)
    assert texts.POLL_PAUSED in menu.text
    await client.press(button(menu, texts.BTN_CREATE_COPY))
    copy = (await repo.list_active())[-1]
    assert copy.id != source and copy.is_paused
    assert client.scheduler.next_run_time(copy.id) is None

    # A one-time poll has no pause, so such a copy is active.
    menu = await client.press(button(await start(client, source, is_copy=True), "Частота"))
    assert texts.POLL_PAUSED not in menu.text
    await client.press(button(menu, texts.BTN_CREATE_COPY))
    once = (await repo.list_active())[-1]
    assert once.schedule_type is ScheduleType.ONCE and not once.is_paused
    assert client.scheduler.next_run_time(once.id) == once.run_at


async def test_copy_needs_an_active_group(client: Client, repo: PollRepository, groups: GroupRepository) -> None:
    source = await add(repo, "Q")
    await groups.set_status(GROUP_A, GroupStatus.REMOVED)
    menu = await start(client, source, is_copy=True)
    assert (await client.press(button(menu, texts.BTN_CREATE_COPY))).text == texts.ERR_NO_GROUP_SELECTED
    assert len(await repo.list_active()) == 1


async def test_edit_does_not_interrupt_creation(client: Client, repo: PollRepository) -> None:
    poll_id = await add(repo, "Q")
    await client.text("/new")
    assert (await start(client, poll_id)).text == texts.FINISH_CREATION_FIRST
    assert (await client.text("Питання")).text.startswith("Крок 2/7")


async def test_failed_update_rolls_back(repo: PollRepository, groups: GroupRepository) -> None:
    poll_id = await repo.create_poll(make_poll(), make_poll().run_at)
    with pytest.raises(sqlite3.IntegrityError):
        await repo.update_poll(poll_id, make_poll(question="Нове", target_chat_ids=[-42]))
    poll = await repo.get_poll(poll_id)
    assert poll is not None and poll.question != "Нове" and poll.target_chat_ids == [GROUP_A]
