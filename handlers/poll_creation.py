from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from config import Settings
from database.groups import GroupRepository, GroupStatus
from database.repository import NewPoll, PollRepository, ScheduleType
from keyboards.inline import (
    ConfirmCb,
    DayCb,
    GroupPickCb,
    MenuCb,
    ScheduleTypeCb,
    SettingsCb,
    confirm_kb,
    days_kb,
    group_pick_kb,
    schedule_type_kb,
    settings_kb,
)
from services.formatting import (
    format_datetime,
    format_groups,
    format_schedule,
    format_summary,
    group_title,
    yes_no,
)
from services.scheduler import PollScheduler
from services.scheduling import compute_run_at, format_time_of_day, parse_time_of_day
from services.validation import ValidationError, parse_time, validate_options, validate_question
from states import PollCreation, PollEditor

router = Router(name="poll_creation")

TEXT_STATES = (PollCreation.question, PollCreation.options, PollCreation.time)
BUTTON_STATES = (
    PollCreation.settings,
    PollCreation.groups,
    PollCreation.schedule_type,
    PollCreation.day_of_week,
    PollCreation.confirm,
)


def run_at_for(data: dict[str, object], settings: Settings) -> datetime | None:
    if data["schedule_type"] != ScheduleType.ONCE.value:
        return None
    return compute_run_at(
        int(data["day_of_week"]),  # type: ignore[call-overload]
        parse_time_of_day(str(data["time_of_day"])),
        datetime.now(timezone.utc),
        settings.tz,
    )


async def active_groups(groups: GroupRepository) -> list[tuple[int, str]]:
    return [(group.chat_id, group_title(group.chat_id, group.title)) for group in await groups.list()]


async def summary_for(data: dict[str, object], settings: Settings, groups: GroupRepository) -> str:
    chat_ids = list(data["selected_groups"])  # type: ignore[call-overload]
    schedule = format_schedule(
        ScheduleType(data["schedule_type"]),
        int(data["day_of_week"]),
        str(data["time_of_day"]),
        run_at_for(data, settings),
        settings.tz,
    )
    return format_summary(
        str(data["question"]),
        list(data["options"]),
        bool(data["is_anonymous"]),
        bool(data["allows_multiple_answers"]),
        format_groups(chat_ids, await groups.titles(chat_ids)),
        schedule,
    )

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        await message.answer(texts.NOTHING_TO_CANCEL)
        return
    if (await state.get_state() or "").startswith(PollEditor.__name__):
        await state.set_state(None)
        await state.update_data(draft=None)
        await message.answer(texts.EDIT_DISCARDED)
        return
    await state.clear()
    await message.answer(texts.CREATION_CANCELLED)

async def start_creation(message: Message, state: FSMContext, groups: GroupRepository) -> None:
    await state.clear()
    if not await groups.list():
        await message.answer(texts.NO_GROUPS_YET)
        return
    await state.set_state(PollCreation.question)
    await message.answer(texts.ASK_QUESTION)

@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext, groups: GroupRepository) -> None:
    await start_creation(message, state, groups)

@router.callback_query(MenuCb.filter(F.action == "new"))
async def cb_new(callback: CallbackQuery, state: FSMContext, groups: GroupRepository) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await start_creation(callback.message, state, groups)


@router.message(PollCreation.question, F.text)
async def got_question(message: Message, state: FSMContext, settings: Settings) -> None:
    try:
        question = validate_question(message.text)
    except ValidationError as error:
        await message.answer(error.message)
        return
    await state.update_data(question=question)
    await state.set_state(PollCreation.options)
    await message.answer(texts.ASK_OPTIONS.format(max_options=settings.max_poll_options))

@router.message(PollCreation.options, F.text)
async def got_options(message: Message, state: FSMContext, settings: Settings) -> None:
    try:
        options = validate_options(message.text, settings.max_poll_options)
    except ValidationError as error:
        await message.answer(error.message)
        return
    await state.update_data(options=options, is_anonymous=False, allows_multiple_answers=True)
    await state.set_state(PollCreation.settings)
    await message.answer(texts.ASK_SETTINGS, reply_markup=settings_kb(False, True))

@router.callback_query(PollCreation.settings, SettingsCb.filter())
async def cb_settings(
    callback: CallbackQuery,
    callback_data: SettingsCb,
    state: FSMContext,
    groups: GroupRepository,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    data = await state.get_data()
    is_anonymous = bool(data["is_anonymous"])
    allows_multiple = bool(data["allows_multiple_answers"])

    if callback_data.field == "anon":
        is_anonymous = not is_anonymous
    elif callback_data.field == "multi":
        allows_multiple = not allows_multiple
    elif callback_data.field == "next":
        await message.edit_text(
            texts.SETTINGS_CHOSEN.format(anon=yes_no(is_anonymous), multi=yes_no(allows_multiple)),
            reply_markup=None,
        )
        active = await active_groups(groups)
        if not active:
            await state.clear()
            await message.answer(texts.NO_GROUPS_YET)
            await callback.answer()
            return
        selected = [active[0][0]] if len(active) == 1 else []
        await state.update_data(selected_groups=selected)
        await state.set_state(PollCreation.groups)
        await message.answer(texts.ASK_GROUPS, reply_markup=group_pick_kb(active, set(selected)))
        await callback.answer()
        return

    await state.update_data(is_anonymous=is_anonymous, allows_multiple_answers=allows_multiple)
    await message.edit_reply_markup(reply_markup=settings_kb(is_anonymous, allows_multiple))
    await callback.answer()


@router.callback_query(PollCreation.groups, GroupPickCb.filter())
async def cb_groups(
    callback: CallbackQuery,
    callback_data: GroupPickCb,
    state: FSMContext,
    groups: GroupRepository,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    active = await active_groups(groups)
    active_ids = [chat_id for chat_id, _ in active]
    data = await state.get_data()
    selected = {chat_id for chat_id in data.get("selected_groups", []) if chat_id in active_ids}

    if callback_data.action == "next":
        if not selected:
            await callback.answer(texts.ERR_NO_GROUP_SELECTED, show_alert=True)
            return
        chosen = [(chat_id, title) for chat_id, title in active if chat_id in selected]
        await message.edit_text(
            texts.GROUPS_CHOSEN.format(groups=", ".join(title for _, title in chosen)),
            reply_markup=None,
        )
        await state.update_data(selected_groups=[chat_id for chat_id, _ in chosen])
        await state.set_state(PollCreation.schedule_type)
        await message.answer(texts.ASK_SCHEDULE_TYPE, reply_markup=schedule_type_kb())
        await callback.answer()
        return

    if callback_data.action == "all":
        selected = set() if len(selected) == len(active_ids) else set(active_ids)
    elif callback_data.chat_id in selected:
        selected.discard(callback_data.chat_id)
    elif callback_data.chat_id in active_ids:
        selected.add(callback_data.chat_id)
    await state.update_data(selected_groups=[chat_id for chat_id in active_ids if chat_id in selected])
    await message.edit_reply_markup(reply_markup=group_pick_kb(active, selected))
    await callback.answer()

@router.callback_query(PollCreation.schedule_type, ScheduleTypeCb.filter())
async def cb_schedule_type(callback: CallbackQuery, callback_data: ScheduleTypeCb, state: FSMContext) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    schedule_type = ScheduleType(callback_data.value)
    label = texts.BTN_ONCE if schedule_type is ScheduleType.ONCE else texts.BTN_WEEKLY
    await state.update_data(schedule_type=schedule_type.value)
    await message.edit_text(texts.SCHEDULE_TYPE_CHOSEN.format(value=label.lower()), reply_markup=None)
    await state.set_state(PollCreation.day_of_week)
    await message.answer(texts.ASK_DAY, reply_markup=days_kb())
    await callback.answer()

@router.callback_query(PollCreation.day_of_week, DayCb.filter(F.day.in_(range(7))))
async def cb_day(callback: CallbackQuery, callback_data: DayCb, state: FSMContext) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    await state.update_data(day_of_week=callback_data.day)
    await message.edit_text(texts.DAY_CHOSEN.format(day=texts.WEEKDAYS_FULL[callback_data.day]), reply_markup=None)
    await state.set_state(PollCreation.time)
    await message.answer(texts.ASK_TIME)
    await callback.answer()

@router.message(PollCreation.time, F.text)
async def got_time(message: Message, state: FSMContext, settings: Settings, groups: GroupRepository) -> None:
    try:
        time_of_day = parse_time(message.text)
    except ValidationError as error:
        await message.answer(error.message)
        return
    await state.update_data(time_of_day=format_time_of_day(time_of_day))
    await state.set_state(PollCreation.confirm)
    data = await state.get_data()
    summary = await summary_for(data, settings, groups)
    await message.answer(f"{texts.CONFIRM_HEADER}\n\n{summary}", reply_markup=confirm_kb())


@router.callback_query(PollCreation.confirm, ConfirmCb.filter(F.action == "create"))
async def cb_create(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    repo: PollRepository,
    groups: GroupRepository,
    poll_scheduler: PollScheduler,
) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    data = await state.get_data()
    await state.clear()
    active_ids = {group.chat_id for group in await groups.list([GroupStatus.ACTIVE])}
    target_chat_ids = [chat_id for chat_id in data["selected_groups"] if chat_id in active_ids]
    if not target_chat_ids:
        await message.edit_reply_markup(reply_markup=None)
        await callback.answer(texts.ERR_GROUPS_GONE, show_alert=True)
        return
    new_poll = NewPoll(
        target_chat_ids=target_chat_ids,
        question=str(data["question"]),
        options=list(data["options"]),
        is_anonymous=bool(data["is_anonymous"]),
        allows_multiple_answers=bool(data["allows_multiple_answers"]),
        schedule_type=ScheduleType(data["schedule_type"]),
        day_of_week=int(data["day_of_week"]),
        time_of_day=str(data["time_of_day"]),
        run_at=run_at_for(data, settings),
        created_by=callback.from_user.id,
    )
    poll_id = await repo.create_poll(new_poll, datetime.now(timezone.utc))
    poll = await repo.get_poll(poll_id)
    assert poll is not None
    poll_scheduler.add_poll_job(poll)

    next_run = poll_scheduler.next_run_time(poll_id)
    await message.edit_reply_markup(reply_markup=None)
    await message.answer(
        texts.POLL_CREATED.format(
            poll_id=poll_id,
            schedule=format_schedule(poll.schedule_type, poll.day_of_week, poll.time_of_day, poll.run_at, settings.tz),
            groups=format_groups(poll.target_chat_ids, await groups.titles(poll.target_chat_ids)),
            next_run=format_datetime(next_run, settings.tz) if next_run else "—",
        )
    )
    await callback.answer()


@router.callback_query(PollCreation.confirm, ConfirmCb.filter(F.action == "abort"))
async def cb_abort(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(texts.CREATION_CANCELLED)
    await callback.answer()

@router.message(StateFilter(*TEXT_STATES))
async def expected_text(message: Message) -> None:
    await message.answer(texts.TEXT_EXPECTED)


@router.message(StateFilter(*BUTTON_STATES))
async def expected_button(message: Message) -> None:
    await message.answer(texts.USE_BUTTONS)
