import asyncio
import logging
from collections.abc import Iterable
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import Message

import texts
from database.repository import Poll, PollRepository, PollStatus, ScheduleType

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 1000


async def notify_admins(bot: Bot, admin_ids: Iterable[int], text: str) -> None:
    for admin_id in admin_ids:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)


async def _send(bot: Bot, poll: Poll) -> Message:
    # aiogram 3.31: options accepts list[InputPollOption | str].
    return await bot.send_poll(
        chat_id=poll.target_chat_id,
        question=poll.question,
        options=list(poll.options),
        is_anonymous=poll.is_anonymous,
        allows_multiple_answers=poll.allows_multiple_answers,
    )


async def _send_with_retry(bot: Bot, repo: PollRepository, poll: Poll) -> Message | None:
    try:
        return await _send(bot, poll)
    except TelegramRetryAfter as error:
        logger.warning("Poll %s: flood control, retrying in %s s", poll.id, error.retry_after)
        await asyncio.sleep(error.retry_after)
    fresh = await repo.get_poll(poll.id)
    if fresh is None or fresh.status is not PollStatus.ACTIVE:
        logger.info("Poll %s is no longer active after waiting, skipping", poll.id)
        return None
    return await _send(bot, fresh)


async def _publish(bot: Bot, repo: PollRepository, admin_ids: Iterable[int], poll_id: int) -> None:
    poll = await repo.get_poll(poll_id)
    if poll is None or poll.status is not PollStatus.ACTIVE:
        logger.info("Poll %s is not active, skipping send", poll_id)
        return

    is_once = poll.schedule_type is ScheduleType.ONCE
    try:
        message = await _send_with_retry(bot, repo, poll)
    except Exception as error:
        error_text = f"{type(error).__name__}: {error}"[:MAX_ERROR_LENGTH]
        logger.error("Failed to send poll %s: %s", poll_id, error_text)
        await repo.record_error(poll_id, error_text, new_status=PollStatus.FAILED if is_once else None)
        await notify_admins(bot, admin_ids, texts.ADMIN_SEND_ERROR.format(poll_id=poll_id, error=error_text))
        return

    if message is None:
        return
    await repo.record_send(
        poll_id,
        message.chat.id,
        message.message_id,
        datetime.now(timezone.utc),
        new_status=PollStatus.DONE if is_once else None,
    )
    logger.info("Poll %s sent to chat %s (message %s)", poll_id, message.chat.id, message.message_id)


async def publish_poll(bot: Bot, repo: PollRepository, admin_ids: Iterable[int], poll_id: int) -> None:
    """Scheduler job entry point. Never raises, so the scheduler keeps running."""
    try:
        await _publish(bot, repo, admin_ids, poll_id)
    except Exception:
        logger.exception("Unexpected error while publishing poll %s", poll_id)
