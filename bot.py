import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats

import texts
from config import Settings
from database import AdminRepository, GroupRepository, PollRepository, connect
from handlers import get_routers
from middlewares.admin_only import AdminOnlyMiddleware
from services.access import AccessService
from services.group_sync import sync_groups
from services.scheduler import PollScheduler

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = Settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    conn = await connect(settings.db_path)
    repo = PollRepository(conn)
    groups = GroupRepository(conn)
    admins = AdminRepository(conn)
    access = AccessService(settings.owner_ids, admins)
    bot = Bot(settings.bot_token)
    poll_scheduler = PollScheduler(bot, repo, groups, access, settings)

    dp = Dispatcher(storage=MemoryStorage())
    dp["settings"] = settings
    dp["repo"] = repo
    dp["groups"] = groups
    dp["admins"] = admins
    dp["access"] = access
    dp["poll_scheduler"] = poll_scheduler

    admin_only = AdminOnlyMiddleware(access)
    dp.message.outer_middleware(admin_only)
    dp.callback_query.outer_middleware(admin_only)
    dp.include_routers(*get_routers())

    try:
        await bot.set_my_commands(
            [BotCommand(command=name, description=description) for name, description in texts.COMMANDS.items()],
            scope=BotCommandScopeAllPrivateChats(),
        )
        await sync_groups(bot, groups, settings.group_id)
        poll_scheduler.start()
        await poll_scheduler.restore_jobs()
        active_groups = await groups.list()
        logger.info("Bot started, timezone %s, %d active group(s)", settings.timezone, len(active_groups))
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        poll_scheduler.shutdown()
        await conn.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
