from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from config import Settings
from database.groups import GroupRepository
from database.repository import Poll, PollRepository, PollStatus
from keyboards.inline import CancelPollCb, MenuCb, PollCardCb, cancel_poll_confirm_kb, main_menu_kb, poll_card_kb
from services.formatting import format_datetime, format_poll_card, format_poll_details
from services.access import Role
from services.scheduler import PollScheduler

router = Router(name="admin_menu")
fallback_router = Router(name="fallback")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.START, reply_markup=main_menu_kb())


@router.message(Command("help"))
async def cmd_help(message: Message, role: Role) -> None:
    await message.answer(texts.HELP + (texts.HELP_OWNER if role is Role.OWNER else ""))


async def send_active_polls(
    message: Message,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    polls = await repo.list_active()
    if not polls:
        await message.answer(texts.NO_ACTIVE_POLLS)
        return
    titles = await groups.titles({chat_id for poll in polls for chat_id in poll.target_chat_ids})
    for poll in polls:
        await message.answer(format_poll_card(poll, settings.tz, titles), reply_markup=poll_card_kb(poll))


@router.message(Command("list"))
async def cmd_list(message: Message, repo: PollRepository, groups: GroupRepository, settings: Settings) -> None:
    await send_active_polls(message, repo, groups, settings)


@router.callback_query(MenuCb.filter(F.action == "list"))
async def cb_list(
    callback: CallbackQuery,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_active_polls(callback.message, repo, groups, settings)


async def _show_card(
    message: Message,
    poll: Poll,
    expanded: bool,
    groups: GroupRepository,
    settings: Settings,
    poll_scheduler: PollScheduler,
) -> None:
    titles = await groups.titles(set(poll.target_chat_ids))
    if expanded:
        text = format_poll_details(poll, settings.tz, titles, poll_scheduler.next_run_time(poll.id))
    else:
        text = format_poll_card(poll, settings.tz, titles)
    try:
        await message.edit_text(text, reply_markup=poll_card_kb(poll, expanded))
    except TelegramBadRequest as error:
        # A double tap renders the same card twice, Telegram rejects the second edit.
        if "message is not modified" not in error.message:
            raise


@router.callback_query(PollCardCb.filter())
async def cb_poll_card(
    callback: CallbackQuery,
    callback_data: PollCardCb,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
    poll_scheduler: PollScheduler,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    poll_id = callback_data.poll_id
    changed = False
    if callback_data.action in ("pause", "resume"):
        changed = await repo.set_paused(poll_id, callback_data.action == "pause")

    poll = await repo.get_poll(poll_id)
    if poll is None or poll.status is not PollStatus.ACTIVE:
        await message.edit_reply_markup(reply_markup=None)
        await callback.answer(texts.POLL_NOT_ACTIVE)
        return

    toast = None
    if changed and poll.is_paused:
        poll_scheduler.remove_poll_job(poll_id)
        toast = texts.TOAST_PAUSED
    elif changed:
        poll_scheduler.add_poll_job(poll)
        next_run = poll_scheduler.next_run_time(poll_id)
        toast = texts.TOAST_RESUMED.format(date=format_datetime(next_run, settings.tz) if next_run else "—")
    await _show_card(message, poll, callback_data.expanded, groups, settings, poll_scheduler)
    await callback.answer(toast)


@router.callback_query(CancelPollCb.filter())
async def cb_cancel_poll(
    callback: CallbackQuery,
    callback_data: CancelPollCb,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
    poll_scheduler: PollScheduler,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    poll_id = callback_data.poll_id

    if callback_data.step == "ask":
        await message.edit_reply_markup(reply_markup=cancel_poll_confirm_kb(poll_id))
    elif callback_data.step == "no":
        poll = await repo.get_poll(poll_id)
        if poll is None or poll.status is not PollStatus.ACTIVE:
            await message.edit_reply_markup(reply_markup=None)
            await callback.answer(texts.POLL_NOT_ACTIVE)
            return
        await _show_card(message, poll, False, groups, settings, poll_scheduler)
    elif callback_data.step == "yes":
        cancelled = await repo.update_status(poll_id, PollStatus.CANCELLED, expected_status=PollStatus.ACTIVE)
        poll_scheduler.remove_poll_job(poll_id)
        status_line = texts.POLL_CANCELLED if cancelled else texts.POLL_NOT_ACTIVE
        await message.edit_text(f"{message.text}\n\n{status_line}", reply_markup=None)
    await callback.answer()


@fallback_router.callback_query()
async def cb_stale(callback: CallbackQuery) -> None:
    await callback.answer(texts.STALE_BUTTON)


@fallback_router.message(F.chat.type == ChatType.PRIVATE)
async def unknown_message(message: Message) -> None:
    await message.answer(texts.UNKNOWN_INPUT)
