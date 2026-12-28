from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from handlers.poll_creation import got_options
from keyboards.inline import settings_kb


async def test_new_poll_defaults_to_public_with_multiple_answers() -> None:
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))
    message = SimpleNamespace(text="A\nB", answer=AsyncMock())
    await got_options(message, state, SimpleNamespace(max_poll_options=12))  # type: ignore[arg-type]
    data = await state.get_data()
    assert data["is_anonymous"] is False
    assert data["allows_multiple_answers"] is True
    assert message.answer.await_args.kwargs["reply_markup"] == settings_kb(False, True)
