from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Chat, Message, TelegramObject

import texts


class AdminOnlyMiddleware(BaseMiddleware):

    def __init__(self, admin_ids: frozenset[int]) -> None:
        self._admin_ids = admin_ids

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        chat: Chat | None
        if isinstance(event, Message):
            chat = event.chat
        elif isinstance(event, CallbackQuery):
            chat = event.message.chat if event.message is not None else None
        else:
            return await handler(event, data)

        if chat is None or chat.type != ChatType.PRIVATE:
            return None

        user = event.from_user
        if user is None or user.id not in self._admin_ids:
            if isinstance(event, Message):
                await event.answer(texts.NO_ACCESS)
            else:
                await event.answer(texts.NO_ACCESS, show_alert=True)
            return None

        return await handler(event, data)
