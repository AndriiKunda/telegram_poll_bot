from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Chat, Message, TelegramObject

import texts
from services.access import AccessService

INVITE_PREFIX = "inv_"


def is_invite_start(message: Message) -> bool:
    return (message.text or "").startswith(f"/start {INVITE_PREFIX}")


def is_group_service_message(message: Message) -> bool:
    return bool(message.migrate_to_chat_id or message.migrate_from_chat_id or message.new_chat_title)


class AdminOnlyMiddleware(BaseMiddleware):
    """Private chats: owners and admins only (plus invite links). Groups: service messages only."""

    def __init__(self, access: AccessService) -> None:
        self._access = access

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

        if chat is None:
            return None
        if chat.type != ChatType.PRIVATE:
            if isinstance(event, Message) and is_group_service_message(event):
                return await handler(event, data)
            return None

        user = event.from_user
        role = await self._access.role(user.id) if user is not None else None
        data["role"] = role
        if role is None:
            if isinstance(event, Message) and is_invite_start(event):
                return await handler(event, data)
            if isinstance(event, Message):
                await event.answer(texts.NO_ACCESS)
            else:
                await event.answer(texts.NO_ACCESS, show_alert=True)
            return None

        return await handler(event, data)
