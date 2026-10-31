from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from config import Settings
from database.groups import GroupRepository
from database.repository import PollRepository, PollStatus
from keyboards.inline import CancelPollCb, MenuCb, cancel_poll_confirm_kb, cancel_poll_kb, main_menu_kb
from services.formatting import format_poll_card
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
        await message.answer(format_poll_card(poll, settings.tz, titles), reply_markup=cancel_poll_kb(poll.id))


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


@router.callback_query(CancelPollCb.filter())
async def cb_cancel_poll(
    callback: CallbackQuery,
    callback_data: CancelPollCb,
    repo: PollRepository,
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
        await message.edit_reply_markup(reply_markup=cancel_poll_kb(poll_id))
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
