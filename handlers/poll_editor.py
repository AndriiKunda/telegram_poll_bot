"""Editing and copying polls. Both work on a draft; nothing is stored until it is saved."""

import secrets
from datetime import datetime, timezone
from typing import Any

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

import texts
from config import Settings
from database.groups import GroupRepository
from database.repository import NewPoll, Poll, PollRepository, PollStatus, ScheduleType
from handlers.admin_menu import show_card
from handlers.poll_creation import active_groups, run_at_for, summary_for
from handlers.poll_list import edit_card
from keyboards.inline import (
    DayCb,
    EditorCb,
    EditStartCb,
    GroupPickCb,
    back_to_list_kb,
    days_kb,
    editor_back_kb,
    editor_kb,
    group_pick_kb,
)
from services.scheduler import PollScheduler
from services.scheduling import format_time_of_day
from services.validation import ValidationError, parse_time, validate_options, validate_question
from states import PollCreation, PollEditor

router = Router(name="poll_editor")

Draft = dict[str, Any]


def _draft_from(poll: Poll, is_copy: bool) -> Draft:
    return {
        "id": secrets.randbelow(10**9),  # ties buttons to this draft, older menus become stale
        "source_id": poll.id,
        "is_copy": is_copy,
        "question": poll.question,
        "options": poll.options,
        "is_anonymous": poll.is_anonymous,
        "allows_multiple_answers": poll.allows_multiple_answers,
        "selected_groups": poll.target_chat_ids,
        "schedule_type": poll.schedule_type.value,
        "day_of_week": poll.day_of_week,
        "time_of_day": poll.time_of_day,
        "is_paused": poll.is_paused,
    }


async def _get_draft(state: FSMContext) -> Draft | None:
    return (await state.get_data()).get("draft")


async def _render_menu(
    draft: Draft, settings: Settings, groups: GroupRepository
) -> tuple[str, InlineKeyboardMarkup]:
    header = texts.COPY_HEADER if draft["is_copy"] else texts.EDIT_HEADER
    text = f"{header.format(poll_id=draft['source_id'])}\n\n{await summary_for(draft, settings, groups)}"
    if _stays_paused(draft):
        text += f"\n{texts.POLL_PAUSED}"
    return text, editor_kb(draft)


def _stays_paused(draft: Draft) -> bool:
    """A copy inherits the pause of its source. One-time polls can't be paused."""
    return draft["is_paused"] and draft["schedule_type"] == ScheduleType.WEEKLY.value


async def _update(state: FSMContext, draft: Draft, **changes: Any) -> Draft:
    """Store the changes and return to the editor menu."""
    draft = {**draft, **changes}
    await state.update_data(draft=draft)
    await state.set_state(PollEditor.menu)
    return draft


@router.callback_query(EditStartCb.filter())
async def cb_start(
    callback: CallbackQuery,
    callback_data: EditStartCb,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    if (await state.get_state() or "").startswith(PollCreation.__name__):
        await callback.answer(texts.FINISH_CREATION_FIRST, show_alert=True)
        return
    poll = await repo.get_poll(callback_data.poll_id)
    if poll is None or poll.status is not PollStatus.ACTIVE:
        await edit_card(message, texts.POLL_NOT_ACTIVE, back_to_list_kb(callback_data.poll_id))
        await callback.answer(texts.POLL_NOT_ACTIVE)
        return
    draft = _draft_from(poll, callback_data.is_copy)
    if draft["is_copy"]:
        active_ids = {chat_id for chat_id, _ in await active_groups(groups)}
        draft["selected_groups"] = [chat_id for chat_id in poll.target_chat_ids if chat_id in active_ids]
    draft = await _update(state, draft)
    await edit_card(message, *await _render_menu(draft, settings, groups))
    await callback.answer()


@router.callback_query(EditorCb.filter())
async def cb_editor(
    callback: CallbackQuery,
    callback_data: EditorCb,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
    poll_scheduler: PollScheduler,
) -> None:
    message = callback.message
    draft = await _get_draft(state)
    if not isinstance(message, Message) or draft is None or draft["id"] != callback_data.draft_id:
        await callback.answer(texts.STALE_BUTTON)
        return
    action = callback_data.action

    if action == "save":
        await _save(callback, message, draft, state, repo, groups, settings, poll_scheduler)
        return
    if action == "discard":
        await _close(state)
        poll = await repo.get_poll(draft["source_id"])
        if poll is None or poll.status is not PollStatus.ACTIVE:
            await edit_card(message, texts.POLL_NOT_ACTIVE, back_to_list_kb(draft["source_id"]))
        else:
            await show_card(message, poll, False, groups, settings, poll_scheduler)
        await callback.answer(texts.EDIT_DISCARDED)
        return

    back = editor_back_kb(draft["id"])
    if action == "question":
        await state.set_state(PollEditor.question)
        await edit_card(message, texts.EDIT_QUESTION.format(current=draft["question"]), back)
    elif action == "options":
        await state.set_state(PollEditor.options)
        text = texts.EDIT_OPTIONS.format(max_options=settings.max_poll_options, current="\n".join(draft["options"]))
        await edit_card(message, text, back)
    elif action == "time":
        await state.set_state(PollEditor.time)
        await edit_card(message, texts.EDIT_TIME.format(current=draft["time_of_day"]), back)
    elif action == "day":
        await state.set_state(PollEditor.day)
        await edit_card(message, texts.EDIT_DAY, editor_back_kb(draft["id"], days_kb()))
    elif action == "groups":
        available = await active_groups(groups)
        if not available:
            await callback.answer(texts.NO_GROUPS_YET, show_alert=True)
            return
        active_ids = {chat_id for chat_id, _ in available}
        picked = [chat_id for chat_id in draft["selected_groups"] if chat_id in active_ids]
        await state.update_data(draft={**draft, "picked": picked})
        await state.set_state(PollEditor.groups)
        await edit_card(message, texts.EDIT_GROUPS, _groups_kb(available, picked, draft["id"]))
    else:
        changes: Draft = {}
        if action == "anon":
            changes["is_anonymous"] = not draft["is_anonymous"]
        elif action == "multi":
            changes["allows_multiple_answers"] = not draft["allows_multiple_answers"]
        elif action == "type":
            is_weekly = draft["schedule_type"] == ScheduleType.WEEKLY.value
            changes["schedule_type"] = (ScheduleType.ONCE if is_weekly else ScheduleType.WEEKLY).value
        draft = await _update(state, draft, **changes)  # "back" changes nothing
        await edit_card(message, *await _render_menu(draft, settings, groups))
    await callback.answer()


async def _close(state: FSMContext) -> None:
    await state.set_state(None)
    await state.update_data(draft=None)


async def _save(
    callback: CallbackQuery,
    message: Message,
    draft: Draft,
    state: FSMContext,
    repo: PollRepository,
    groups: GroupRepository,
    settings: Settings,
    poll_scheduler: PollScheduler,
) -> None:
    if not draft["selected_groups"]:
        await callback.answer(texts.ERR_NO_GROUP_SELECTED, show_alert=True)
        return
    await _close(state)  # first, so a double tap can't save twice
    new_poll = NewPoll(
        target_chat_ids=list(draft["selected_groups"]),
        question=draft["question"],
        options=list(draft["options"]),
        is_anonymous=draft["is_anonymous"],
        allows_multiple_answers=draft["allows_multiple_answers"],
        schedule_type=ScheduleType(draft["schedule_type"]),
        day_of_week=draft["day_of_week"],
        time_of_day=draft["time_of_day"],
        run_at=run_at_for(draft, settings),
        created_by=callback.from_user.id,
    )
    if draft["is_copy"]:
        poll_id = await repo.create_poll(new_poll, datetime.now(timezone.utc))
        if _stays_paused(draft):
            await repo.set_paused(poll_id, True)
        note = texts.COPY_CREATED.format(poll_id=poll_id)
    else:
        poll_id = draft["source_id"]
        note = texts.POLL_SAVED
        if not await repo.update_poll(poll_id, new_poll):
            await edit_card(message, texts.POLL_NOT_ACTIVE, back_to_list_kb(poll_id))
            await callback.answer(texts.POLL_NOT_ACTIVE)
            return
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    if not poll.is_paused:
        poll_scheduler.add_poll_job(poll)
    await show_card(message, poll, True, groups, settings, poll_scheduler, note=note)
    await callback.answer()


def _groups_kb(available: list[tuple[int, str]], picked: list[int], draft_id: int) -> InlineKeyboardMarkup:
    return editor_back_kb(draft_id, group_pick_kb(available, set(picked), texts.BTN_DONE))


@router.callback_query(PollEditor.groups, GroupPickCb.filter())
async def cb_groups(
    callback: CallbackQuery,
    callback_data: GroupPickCb,
    state: FSMContext,
    groups: GroupRepository,
    settings: Settings,
) -> None:
    message = callback.message
    draft = await _get_draft(state)
    if not isinstance(message, Message) or draft is None:
        await callback.answer(texts.STALE_BUTTON)
        return
    available = await active_groups(groups)
    picked = set(draft.get("picked", []))
    ids = [chat_id for chat_id, _ in available]
    if callback_data.action == "all":
        picked = set() if picked >= set(ids) else set(ids)
    elif callback_data.action == "toggle":
        picked ^= {callback_data.chat_id}
    chosen = [chat_id for chat_id in ids if chat_id in picked]

    if callback_data.action == "next":
        if not chosen:
            await callback.answer(texts.ERR_NO_GROUP_SELECTED, show_alert=True)
            return
        draft = await _update(state, draft, selected_groups=chosen)
        await edit_card(message, *await _render_menu(draft, settings, groups))
    else:
        await state.update_data(draft={**draft, "picked": chosen})
        await edit_card(message, texts.EDIT_GROUPS, _groups_kb(available, chosen, draft["id"]))
    await callback.answer()


@router.callback_query(PollEditor.day, DayCb.filter(F.day.in_(range(7))))
async def cb_day(
    callback: CallbackQuery, callback_data: DayCb, state: FSMContext, groups: GroupRepository, settings: Settings
) -> None:
    draft = await _get_draft(state)
    if not isinstance(callback.message, Message) or draft is None:
        await callback.answer(texts.STALE_BUTTON)
        return
    draft = await _update(state, draft, day_of_week=callback_data.day)
    await edit_card(callback.message, *await _render_menu(draft, settings, groups))
    await callback.answer()


@router.message(StateFilter(PollEditor.question, PollEditor.options, PollEditor.time), F.text)
async def got_text(message: Message, state: FSMContext, groups: GroupRepository, settings: Settings) -> None:
    draft = await _get_draft(state)
    assert draft is not None
    current = await state.get_state()
    changes: Draft
    try:
        if current == PollEditor.question.state:
            changes = {"question": validate_question(message.text)}
        elif current == PollEditor.options.state:
            changes = {"options": validate_options(message.text, settings.max_poll_options)}
        else:
            changes = {"time_of_day": format_time_of_day(parse_time(message.text))}
    except ValidationError as error:
        await message.answer(error.message)
        return
    text, markup = await _render_menu(await _update(state, draft, **changes), settings, groups)
    await message.answer(text, reply_markup=markup)


@router.message(StateFilter(PollEditor.question, PollEditor.options, PollEditor.time))
async def expected_text(message: Message) -> None:
    await message.answer(texts.TEXT_EXPECTED)


@router.message(StateFilter(PollEditor))
async def expected_button(message: Message) -> None:
    await message.answer(texts.USE_BUTTONS)
