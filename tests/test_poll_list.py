"""Poll list: order, paging, search. Updates go through the real routers."""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Chat, InlineKeyboardMarkup, Message, Update, User

import texts
from config import Settings
from database import GroupRepository, NewPoll, PollRepository, ScheduleType
from handlers import admin_menu, poll_creation, poll_list
from keyboards.inline import BackToListCb, ListCb
from services.access import Role
from services.formatting import poll_button_label
from tests.conftest import GROUP_A, GROUP_B, NOW

USER = User(id=111, is_bot=False, first_name="A")
CHAT = Chat(id=111, type="private")


class RecordingSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[Any] = []

    async def make_request(self, bot: Bot, method: Any, timeout: int | None = None) -> Any:
        self.calls.append(method)
        return True

    async def close(self) -> None: ...

    async def stream_content(self, *args: Any, **kwargs: Any) -> Any:
        yield b""


class Client:
    def __init__(self, feed: Callable[[Update], Awaitable[Any]], session: RecordingSession) -> None:
        self._feed = feed
        self._session = session

    def _last(self) -> Any:
        return [call for call in self._session.calls if getattr(call, "text", None)][-1]

    async def text(self, text: str) -> Any:
        message = Message(message_id=1, date=NOW, chat=CHAT, from_user=USER, text=text)
        await self._feed(Update(update_id=1, message=message))
        return self._last()

    async def press(self, data: str) -> Any:
        message = Message(message_id=2, date=NOW, chat=CHAT, text="old")
        callback = CallbackQuery(id="1", from_user=USER, chat_instance="1", message=message, data=data)
        await self._feed(Update(update_id=1, callback_query=callback))
        return self._last()


@pytest.fixture
def client(repo: PollRepository, groups: GroupRepository) -> Any:
    session = RecordingSession()
    bot = Bot("1:x", session=session)
    dp = Dispatcher(storage=MemoryStorage())
    settings = Settings(_env_file=None, bot_token="1:x", owner_ids="111")  # type: ignore[call-arg]
    dp.workflow_data.update(repo=repo, groups=groups, settings=settings, poll_scheduler=None, role=Role.OWNER)
    routers = [admin_menu.router, poll_list.router, poll_creation.router, admin_menu.fallback_router]
    dp.include_routers(*routers)
    yield Client(lambda update: dp.feed_update(bot, update), session)
    for router in routers:  # module-level routers can only have one parent
        router._parent_router = None


async def add(repo: PollRepository, question: str, day: int = 0, time: str = "10:00", group: int = GROUP_A) -> int:
    return await repo.create_poll(
        NewPoll([group], question, ["a", "b"], False, True, ScheduleType.WEEKLY, day, time, None, 111), NOW
    )


def labels(markup: InlineKeyboardMarkup) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row]


async def test_sorted_by_day_and_time(client: Client, repo: PollRepository) -> None:
    await add(repo, "Пізно", 4, "09:00")
    paused = await add(repo, "Середа", 2, "18:30")
    await add(repo, "Рано", 2, "09:05")
    await repo.set_paused(paused, True)
    sent = await client.text("/list")
    assert "3" in sent.text
    assert labels(sent.reply_markup)[:3] == ["Ср 09:05 · Рано", "⏸ Ср 18:30 · Середа", "Пт 09:00 · Пізно"]


async def test_paging_and_back(client: Client, repo: PollRepository) -> None:
    ids = [await add(repo, f"Q{index}") for index in range(15)]
    first = labels((await client.text("/list")).reply_markup)
    assert first[9:] == ["Пн 10:00 · Q9", "1/2", "➡️", texts.BTN_SEARCH]
    second = labels((await client.press(ListCb(action="page", page=1).pack())).reply_markup)
    assert second == [f"Пн 10:00 · Q{index}" for index in range(10, 15)] + ["⬅️", "2/2", texts.BTN_SEARCH]
    assert labels((await client.press(BackToListCb(poll_id=ids[12]).pack())).reply_markup) == second
    # A page that no longer exists falls back to the last one.
    assert labels((await client.press(ListCb(action="page", page=9).pack())).reply_markup) == second


async def test_find_by_question_and_group(client: Client, repo: PollRepository) -> None:
    await add(repo, "Хто буде на ЗУСТРІЧІ?")
    await add(repo, "Обід", group=GROUP_B)
    assert labels((await client.text("/find зустріч")).reply_markup)[0] == "Пн 10:00 · Хто буде на ЗУСТРІЧІ?"
    assert labels((await client.text("/find група б")).reply_markup)[0] == "Пн 10:00 · Обід"
    empty = await client.text("/find щось")
    assert "нічого не знайдено" in empty.text
    everything = await client.press(ListCb(action="reset").pack())
    assert len(labels(everything.reply_markup)) == 3


async def test_search_button_and_back_keeps_results(client: Client, repo: PollRepository) -> None:
    lunch = await add(repo, "Обід")
    await add(repo, "Зустріч")
    assert (await client.press(ListCb(action="search").pack())).text == texts.ASK_SEARCH
    found = labels((await client.text("обід")).reply_markup)
    assert found == ["Пн 10:00 · Обід", texts.BTN_SEARCH, texts.BTN_SEARCH_RESET]
    assert labels((await client.press(BackToListCb(poll_id=lunch).pack())).reply_markup) == found
    # Search is over: plain text is not a query any more.
    assert (await client.text("зустріч")).text == texts.UNKNOWN_INPUT


async def test_cancel_search(client: Client, repo: PollRepository) -> None:
    await client.text("/find")
    assert (await client.text("/cancel")).text == texts.SEARCH_CANCELLED
    assert (await client.text("/cancel")).text == texts.NOTHING_TO_CANCEL


async def test_search_does_not_break_creation(client: Client, repo: PollRepository) -> None:
    await add(repo, "Обід")
    await client.text("/new")
    await client.text("Нове питання")
    assert (await client.text("/find")).text == texts.FINISH_CREATION_FIRST
    await client.text("/find обід")
    assert (await client.text("A\nB")).text == texts.ASK_SETTINGS


async def test_label_for_once_and_long_question(repo: PollRepository, groups: GroupRepository) -> None:
    from zoneinfo import ZoneInfo

    poll = await repo.get_poll(await add(repo, "довге\nпитання " * 10))
    assert poll is not None
    once = replace(poll, run_at=datetime(2026, 12, 30, 16, 30, tzinfo=timezone.utc))
    label = poll_button_label(once, ZoneInfo("Europe/Kyiv"))
    assert label.startswith("Ср 30.12 18:30 · довге питання") and label.endswith("…")
    assert "\n" not in label
