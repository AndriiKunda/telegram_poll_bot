import logging
from datetime import datetime, timezone

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import JOIN_TRANSITION, LEAVE_TRANSITION, ChatMemberUpdatedFilter, Command
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message

import texts
from database.groups import GroupRepository, GroupStatus
from keyboards.inline import (
    GroupManageCb,
    GroupReviewCb,
    group_manage_confirm_kb,
    group_manage_kb,
    group_review_kb,
)
from services.access import AccessService
from services.formatting import group_title
from services.publisher import notify_admins

logger = logging.getLogger(__name__)

router = Router(name="groups")

IN_GROUP = F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP})


async def _leave(bot: Bot, chat_id: int) -> None:
    try:
        await bot.leave_chat(chat_id)
    except Exception as error:
        logger.warning("Cannot leave group %s: %s", chat_id, error)


# --- Bot added to / removed from a group ---


@router.my_chat_member(IN_GROUP, ChatMemberUpdatedFilter(JOIN_TRANSITION))
async def bot_added(event: ChatMemberUpdated, bot: Bot, groups: GroupRepository, access: AccessService) -> None:
    adder = event.from_user
    role = await access.role(adder.id)
    title = group_title(event.chat.id, event.chat.title)
    status = GroupStatus.ACTIVE if role else GroupStatus.PENDING
    await groups.upsert(event.chat.id, event.chat.title or "", status, adder.id, datetime.now(timezone.utc))
    logger.info("Added to group %s (%s) by %s, status %s", event.chat.id, title, adder.id, status)

    if role:
        await notify_admins(bot, [adder.id], texts.GROUP_ADDED.format(title=title))
        return
    text = texts.GROUP_PENDING.format(title=title, user=adder.full_name)
    for admin_id in await access.admin_ids():
        try:
            await bot.send_message(admin_id, text, reply_markup=group_review_kb(event.chat.id))
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)


@router.my_chat_member(IN_GROUP, ChatMemberUpdatedFilter(LEAVE_TRANSITION))
async def bot_removed(event: ChatMemberUpdated, bot: Bot, groups: GroupRepository, access: AccessService) -> None:
    group = await groups.get(event.chat.id)
    if group is None:
        return
    await groups.set_status(event.chat.id, GroupStatus.REMOVED)
    logger.info("Removed from group %s", event.chat.id)
    if group.status is GroupStatus.ACTIVE:
        title = group_title(group.chat_id, event.chat.title or group.title)
        await notify_admins(bot, await access.admin_ids(), texts.GROUP_REMOVED.format(title=title))


# --- Service messages inside groups ---


@router.message(IN_GROUP, F.migrate_to_chat_id)
async def group_migrated_to(message: Message, groups: GroupRepository) -> None:
    assert message.migrate_to_chat_id is not None
    await groups.migrate(message.chat.id, message.migrate_to_chat_id)


@router.message(IN_GROUP, F.migrate_from_chat_id)
async def group_migrated_from(message: Message, groups: GroupRepository) -> None:
    assert message.migrate_from_chat_id is not None
    await groups.migrate(message.migrate_from_chat_id, message.chat.id)


@router.message(IN_GROUP, F.new_chat_title)
async def group_renamed(message: Message, groups: GroupRepository) -> None:
    assert message.new_chat_title is not None
    await groups.set_title(message.chat.id, message.new_chat_title)


# --- Admin side: approve pending groups, list and remove ---


@router.callback_query(GroupReviewCb.filter())
async def cb_review(callback: CallbackQuery, callback_data: GroupReviewCb, bot: Bot, groups: GroupRepository) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    group = await groups.get(callback_data.chat_id)
    title = group_title(callback_data.chat_id, group.title if group else None)
    if callback_data.action == "approve":
        changed = await groups.set_status(
            callback_data.chat_id, GroupStatus.ACTIVE, expected_status=GroupStatus.PENDING
        )
        result = texts.GROUP_APPROVED.format(title=title)
    else:
        changed = await groups.set_status(
            callback_data.chat_id, GroupStatus.REMOVED, expected_status=GroupStatus.PENDING
        )
        if changed:
            await _leave(bot, callback_data.chat_id)
        result = texts.GROUP_REJECTED.format(title=title)
    await message.edit_text(result if changed else texts.GROUP_ALREADY_HANDLED, reply_markup=None)
    await callback.answer()


@router.message(Command("groups"))
async def cmd_groups(message: Message, groups: GroupRepository) -> None:
    items = await groups.list([GroupStatus.ACTIVE, GroupStatus.PENDING])
    if not items:
        await message.answer(texts.NO_GROUPS)
        return
    for group in items:
        is_active = group.status is GroupStatus.ACTIVE
        text = texts.GROUP_CARD.format(
            title=group_title(group.chat_id, group.title),
            status=texts.GROUP_STATUS_ACTIVE if is_active else texts.GROUP_STATUS_PENDING,
        )
        keyboard = group_manage_kb(group.chat_id) if is_active else group_review_kb(group.chat_id)
        await message.answer(text, reply_markup=keyboard)


@router.callback_query(GroupManageCb.filter())
async def cb_manage(callback: CallbackQuery, callback_data: GroupManageCb, bot: Bot, groups: GroupRepository) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    chat_id = callback_data.chat_id
    if callback_data.step == "ask":
        await message.edit_reply_markup(reply_markup=group_manage_confirm_kb(chat_id))
    elif callback_data.step == "no":
        await message.edit_reply_markup(reply_markup=group_manage_kb(chat_id))
    elif callback_data.step == "yes":
        changed = await groups.set_status(chat_id, GroupStatus.REMOVED, expected_status=GroupStatus.ACTIVE)
        if changed:
            await _leave(bot, chat_id)
        status_line = texts.GROUP_REMOVED_BY_ADMIN if changed else texts.GROUP_ALREADY_HANDLED
        await message.edit_text(f"{message.text}\n\n{status_line}", reply_markup=None)
    await callback.answer()
