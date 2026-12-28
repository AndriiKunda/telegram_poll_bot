"""Command menu: everyone sees the common commands, owners also see theirs."""

import logging
from collections.abc import Iterable, Mapping

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats, BotCommandScopeChat

import texts

logger = logging.getLogger(__name__)


def _commands(items: Mapping[str, str]) -> list[BotCommand]:
    return [BotCommand(command=name, description=description) for name, description in items.items()]


async def set_commands(bot: Bot, owner_ids: Iterable[int]) -> None:
    await bot.set_my_commands(_commands(texts.COMMANDS), scope=BotCommandScopeAllPrivateChats())
    for owner_id in owner_ids:
        try:
            await bot.set_my_commands(
                _commands({**texts.COMMANDS, **texts.OWNER_COMMANDS}), scope=BotCommandScopeChat(chat_id=owner_id)
            )
        except TelegramBadRequest as error:
            # Telegram doesn't know the chat until the owner has started the bot.
            logger.warning("Cannot set the command menu for owner %s: %s", owner_id, error)
