"""The /list menu: one message with a button per poll, paging and search."""

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

import texts
from config import Settings
from database.groups import GroupRepository
from database.repository import PollRepository
from keyboards.inline import BackToListCb, ListCb, MenuCb, poll_list_kb
from services.formatting import poll_button_label
from services.poll_list import PAGE_SIZE, filter_polls, sort_polls
from states import PollSearch

router = Router(name="poll_list")

MAX_QUERY_LENGTH = 50


async def edit_card(message: Message, text: str, reply_markup: InlineKeyboardMarkup | None) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as error:
        # A double tap renders the same text twice, Telegram rejects the second edit.
        if "message is not modified" not in error.message:
            raise


async def render_list(
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
    page: int = 0,
    around_poll_id: int | None = None,
) -> tuple[str, InlineKeyboardMarkup | None]:
    """Text and keyboard of one page. ``around_poll_id`` picks the page holding that poll."""
    query = (await state.get_data()).get("list_query")
    polls = sort_polls(await repo.list_active())
    if not polls:
        return texts.NO_ACTIVE_POLLS, None
    if query:
        titles = await groups.titles({chat_id for poll in polls for chat_id in poll.target_chat_ids})
        polls = filter_polls(polls, query, titles)

    ids = [poll.id for poll in polls]
    if around_poll_id in ids:
        page = ids.index(around_poll_id) // PAGE_SIZE
    pages = max(1, -(-len(polls) // PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    visible = polls[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    if not query:
        text = texts.LIST_HEADER.format(count=len(polls))
    elif polls:
        text = texts.SEARCH_HEADER.format(query=query, count=len(polls))
    else:
        text = texts.SEARCH_EMPTY.format(query=query)
    items = [(poll.id, poll_button_label(poll, settings.tz)) for poll in visible]
    return text, poll_list_kb(items, page, pages, is_search=bool(query))


async def _send_list(
    message: Message,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
    query: str | None,
) -> None:
    if await state.get_state() == PollSearch.query.state:
        await state.set_state(None)
    await state.update_data(list_query=query)
    text, markup = await render_list(state, repo, groups, settings)
    await message.answer(text, reply_markup=markup)


@router.message(Command("list"))
async def cmd_list(
    message: Message, state: FSMContext, repo: PollRepository, groups: GroupRepository, settings: Settings
) -> None:
    await _send_list(message, state, repo, groups, settings, None)


@router.callback_query(MenuCb.filter(F.action == "list"))
async def cb_menu_list(
    callback: CallbackQuery, state: FSMContext, repo: PollRepository, groups: GroupRepository, settings: Settings
) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await _send_list(callback.message, state, repo, groups, settings, None)


async def _is_creating(state: FSMContext) -> bool:
    return await state.get_state() not in (None, PollSearch.query.state)


@router.message(Command("find"))
async def cmd_find(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    query = " ".join((command.args or "").split())[:MAX_QUERY_LENGTH]
    if query:
        await _send_list(message, state, repo, groups, settings, query)
    elif await _is_creating(state):
        await message.answer(texts.FINISH_CREATION_FIRST)
    else:
        await state.set_state(PollSearch.query)
        await message.answer(texts.ASK_SEARCH)


@router.message(Command("cancel"), StateFilter(PollSearch.query))
async def cmd_cancel_search(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await message.answer(texts.SEARCH_CANCELLED)


@router.message(PollSearch.query, F.text, ~F.text.startswith("/"))
async def got_query(
    message: Message, state: FSMContext, repo: PollRepository, groups: GroupRepository, settings: Settings
) -> None:
    query = " ".join((message.text or "").split())[:MAX_QUERY_LENGTH]
    await _send_list(message, state, repo, groups, settings, query)


@router.callback_query(ListCb.filter())
async def cb_list(
    callback: CallbackQuery,
    callback_data: ListCb,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    if callback_data.action == "search":
        if await _is_creating(state):
            await callback.answer(texts.FINISH_CREATION_FIRST, show_alert=True)
            return
        await state.set_state(PollSearch.query)
        await message.answer(texts.ASK_SEARCH)
        await callback.answer()
        return
    if callback_data.action == "reset":
        await state.update_data(list_query=None)
    text, markup = await render_list(state, repo, groups, settings, page=callback_data.page)
    await edit_card(message, text, markup)
    await callback.answer()


@router.callback_query(BackToListCb.filter())
async def cb_back(
    callback: CallbackQuery,
    callback_data: BackToListCb,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    if not isinstance(callback.message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    text, markup = await render_list(state, repo, groups, settings, around_poll_id=callback_data.poll_id)
    await edit_card(callback.message, text, markup)
    await callback.answer()
