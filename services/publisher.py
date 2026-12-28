import asyncio
import logging
from collections.abc import Iterable
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramMigrateToChat, TelegramRetryAfter
from aiogram.types import Message

import texts
from database.groups import GroupRepository, GroupStatus
from database.repository import Poll, PollRepository, PollStatus, ScheduleType
from services.access import AccessService
from services.formatting import group_title

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 1000


async def notify_admins(bot: Bot, admin_ids: Iterable[int], text: str) -> None:
    for admin_id in admin_ids:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)


async def _send(bot: Bot, poll: Poll, chat_id: int) -> Message:
    # aiogram 3.31: options accepts list[InputPollOption | str].
    return await bot.send_poll(
        chat_id=chat_id,
        question=poll.question,
        options=list(poll.options),
        is_anonymous=poll.is_anonymous,
        allows_multiple_answers=poll.allows_multiple_answers,
    )


async def _send_with_retry(
    bot: Bot,
    repo: PollRepository,
    groups: GroupRepository,
    poll: Poll,
    chat_id: int,
) -> Message | None:
    """Send to one group. Follows a group->supergroup migration and retries once after RetryAfter.

    Returns None if the poll was cancelled or paused while waiting.
    """
    try:
        return await _send(bot, poll, chat_id)
    except TelegramMigrateToChat as error:
        logger.warning("Group %s migrated to %s", chat_id, error.migrate_to_chat_id)
        await groups.migrate(chat_id, error.migrate_to_chat_id)
        return await _send(bot, poll, error.migrate_to_chat_id)
    except TelegramRetryAfter as error:
        logger.warning("Poll %s: flood control, retrying in %s s", poll.id, error.retry_after)
        await asyncio.sleep(error.retry_after)
    fresh = await repo.get_poll(poll.id)
    if fresh is None or fresh.status is not PollStatus.ACTIVE or fresh.is_paused:
        logger.info("Poll %s is no longer active after waiting, skipping", poll.id)
        return None
    return await _send(bot, fresh, chat_id)


async def _publish(
    bot: Bot,
    repo: PollRepository,
    groups: GroupRepository,
    access: AccessService,
    poll_id: int,
) -> None:
    poll = await repo.get_poll(poll_id)
    if poll is None or poll.status is not PollStatus.ACTIVE or poll.is_paused:
        logger.info("Poll %s is not active or is paused, skipping send", poll_id)
        return

    sent = 0
    failures: list[str] = []
    for chat_id in poll.target_chat_ids:
        group = await groups.get(chat_id)
        title = group_title(chat_id, group.title if group else None)
        if group is None or group.status is not GroupStatus.ACTIVE:
            logger.warning("Poll %s: group %s is not active, skipping", poll_id, chat_id)
            failures.append(texts.SEND_FAILURE_LINE.format(group=title, error=texts.GROUP_UNAVAILABLE))
            continue
        try:
            message = await _send_with_retry(bot, repo, groups, poll, chat_id)
        except Exception as error:
            error_text = f"{type(error).__name__}: {error}"
            logger.error("Failed to send poll %s to %s: %s", poll_id, chat_id, error_text)
            failures.append(texts.SEND_FAILURE_LINE.format(group=title, error=error_text))
            continue
        if message is None:
            return
        await repo.record_send(poll_id, message.chat.id, message.message_id, datetime.now(timezone.utc))
        sent += 1
        logger.info("Poll %s sent to chat %s (message %s)", poll_id, message.chat.id, message.message_id)

    error_summary = "\n".join(failures)[:MAX_ERROR_LENGTH] or None
    new_status = None
    if poll.schedule_type is ScheduleType.ONCE:
        new_status = PollStatus.DONE if sent else PollStatus.FAILED
    await repo.record_error(poll_id, error_summary, new_status=new_status)
    if error_summary:
        await notify_admins(
            bot,
            await access.admin_ids(),
            texts.ADMIN_SEND_ERROR.format(poll_id=poll_id, question=poll.question, error=error_summary),
        )


async def publish_poll(
    bot: Bot,
    repo: PollRepository,
    groups: GroupRepository,
    access: AccessService,
    poll_id: int,
) -> None:
    """Scheduler job entry point. Never raises, so the scheduler keeps running."""
    try:
        await _publish(bot, repo, groups, access, poll_id)
    except Exception:
        logger.exception("Unexpected error while publishing poll %s", poll_id)
