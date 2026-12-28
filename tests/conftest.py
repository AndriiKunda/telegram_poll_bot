from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite
import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from config import Settings
from database import AdminRepository, GroupRepository, GroupStatus, PollRepository, connect
from handlers import admin_menu, poll_creation, poll_editor, poll_list
from services.access import AccessService, Role
from services.scheduler import PollScheduler

NOW = datetime(2026, 10, 21, 9, 0, tzinfo=timezone.utc)
GROUP_A = -1001111111111
GROUP_B = -2222222222


@pytest.fixture
async def conn(tmp_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    connection = await connect(str(tmp_path / "nested" / "bot.db"))
    yield connection
    await connection.close()


@pytest.fixture
def repo(conn: aiosqlite.Connection) -> PollRepository:
    return PollRepository(conn)


@pytest.fixture
async def groups(conn: aiosqlite.Connection) -> GroupRepository:
    repository = GroupRepository(conn)
    await repository.upsert(GROUP_A, "Група А", GroupStatus.ACTIVE, 111, NOW)
    await repository.upsert(GROUP_B, "Група Б", GroupStatus.ACTIVE, 111, NOW)
    return repository


@pytest.fixture
def admins(conn: aiosqlite.Connection) -> AdminRepository:
    return AdminRepository(conn)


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
    def __init__(self, feed: Callable[[Update], Awaitable[Any]], session: RecordingSession, scheduler: PollScheduler) -> None:
        self.scheduler = scheduler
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
async def client(repo: PollRepository, groups: GroupRepository, admins: AdminRepository) -> AsyncIterator[Client]:
    session = RecordingSession()
    bot = Bot("1:x", session=session)
    dp = Dispatcher(storage=MemoryStorage())
    settings = Settings(_env_file=None, bot_token="1:x", owner_ids="111")  # type: ignore[call-arg]
    scheduler = PollScheduler(bot, repo, groups, AccessService(settings.owner_ids, admins), settings)
    scheduler.start()
    dp.workflow_data.update(repo=repo, groups=groups, settings=settings, poll_scheduler=scheduler, role=Role.OWNER)
    routers = [admin_menu.router, poll_list.router, poll_creation.router, poll_editor.router, admin_menu.fallback_router]
    dp.include_routers(*routers)
    yield Client(lambda update: dp.feed_update(bot, update), session, scheduler)
    for router in routers:  # module-level routers can only have one parent
        router._parent_router = None
    scheduler.shutdown()
