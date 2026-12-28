from typing import Any

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SetMyCommands
from aiogram.types import BotCommandScopeAllPrivateChats

from services.commands import set_commands


async def test_owner_commands_only_for_owners() -> None:
    menus: dict[int | None, set[str]] = {}

    class FakeBot:
        async def set_my_commands(self, commands: list[Any], scope: Any) -> None:
            chat_id = None if isinstance(scope, BotCommandScopeAllPrivateChats) else scope.chat_id
            if chat_id == 1:
                raise TelegramBadRequest(method=SetMyCommands(commands=commands), message="chat not found")
            menus[chat_id] = {command.command for command in commands}

    await set_commands(FakeBot(), [1, 2])  # type: ignore[arg-type]
    assert menus.keys() == {None, 2}  # an owner without a chat doesn't stop the rest
    assert menus[2] - menus[None] == {"invite", "admins"}
