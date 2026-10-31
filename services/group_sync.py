import logging
from datetime import datetime, timezone

from aiogram import Bot

from database.groups import GroupRepository, GroupStatus

logger = logging.getLogger(__name__)


async def sync_groups(bot: Bot, groups: GroupRepository, legacy_group_id: int | None) -> None:
    """Import GROUP_ID from .env (v1 compatibility) and refresh titles of active groups."""
    if legacy_group_id is not None and await groups.get(legacy_group_id) is None:
        await groups.upsert(legacy_group_id, "", GroupStatus.ACTIVE, None, datetime.now(timezone.utc))
        logger.info("Imported GROUP_ID %s from config", legacy_group_id)

    for group in await groups.list([GroupStatus.ACTIVE, GroupStatus.PENDING]):
        try:
            chat = await bot.get_chat(group.chat_id)
        except Exception as error:
            logger.warning("Cannot read group %s: %s", group.chat_id, error)
            continue
        if chat.title and chat.title != group.title:
            await groups.set_title(group.chat_id, chat.title)
