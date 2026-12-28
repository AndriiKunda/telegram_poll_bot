from typing import Any

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

import texts
from database.repository import Poll, ScheduleType
from services.formatting import yes_no


class MenuCb(CallbackData, prefix="m"):
    action: str  # new | list


class SettingsCb(CallbackData, prefix="s"):
    field: str  # anon | multi | next


class ScheduleTypeCb(CallbackData, prefix="st"):
    value: str  # once | weekly


class DayCb(CallbackData, prefix="d"):
    day: int  # 0..6


class ConfirmCb(CallbackData, prefix="c"):
    action: str  # create | abort


class CancelPollCb(CallbackData, prefix="cp"):
    poll_id: int
    step: str  # ask | yes | no


class PollCardCb(CallbackData, prefix="pc"):
    poll_id: int
    action: str  # show | pause | resume
    expanded: bool  # view to render after the action


class ListCb(CallbackData, prefix="l"):
    action: str  # page | search | reset
    page: int = 0


class BackToListCb(CallbackData, prefix="bl"):
    poll_id: int  # the list opens on the page with this poll


class EditStartCb(CallbackData, prefix="es"):
    poll_id: int
    is_copy: bool


class EditorCb(CallbackData, prefix="e"):
    draft_id: int
    action: str  # question | options | anon | multi | day | time | type | groups | back | save | discard


def main_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_NEW, callback_data=MenuCb(action="new"))
    builder.button(text=texts.BTN_LIST, callback_data=MenuCb(action="list"))
    builder.adjust(1)
    return builder.as_markup()


def settings_kb(is_anonymous: bool, allows_multiple_answers: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_ANON.format(value=yes_no(is_anonymous)), callback_data=SettingsCb(field="anon"))
    builder.button(
        text=texts.BTN_MULTI.format(value=yes_no(allows_multiple_answers)), callback_data=SettingsCb(field="multi")
    )
    builder.button(text=texts.BTN_NEXT, callback_data=SettingsCb(field="next"))
    builder.adjust(1)
    return builder.as_markup()


def schedule_type_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_ONCE, callback_data=ScheduleTypeCb(value="once"))
    builder.button(text=texts.BTN_WEEKLY, callback_data=ScheduleTypeCb(value="weekly"))
    builder.adjust(2)
    return builder.as_markup()


def days_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for day, label in enumerate(texts.WEEKDAYS_SHORT):
        builder.button(text=label, callback_data=DayCb(day=day))
    builder.adjust(7)
    return builder.as_markup()


def confirm_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CREATE, callback_data=ConfirmCb(action="create"))
    builder.button(text=texts.BTN_ABORT, callback_data=ConfirmCb(action="abort"))
    builder.adjust(2)
    return builder.as_markup()


def poll_card_kb(poll: Poll, expanded: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text=texts.BTN_BRIEF if expanded else texts.BTN_DETAILS,
        callback_data=PollCardCb(poll_id=poll.id, action="show", expanded=not expanded),
    )
    if poll.schedule_type is ScheduleType.WEEKLY:
        builder.button(
            text=texts.BTN_RESUME if poll.is_paused else texts.BTN_PAUSE,
            callback_data=PollCardCb(
                poll_id=poll.id, action="resume" if poll.is_paused else "pause", expanded=expanded
            ),
        )
    builder.adjust(2)
    builder.row(
        _button(texts.BTN_EDIT, EditStartCb(poll_id=poll.id, is_copy=False)),
        _button(texts.BTN_COPY, EditStartCb(poll_id=poll.id, is_copy=True)),
    )
    builder.row(_button(texts.BTN_CANCEL_POLL, CancelPollCb(poll_id=poll.id, step="ask")))
    builder.row(_back_button(poll.id))
    return builder.as_markup()


def _button(text: str, data: CallbackData) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data.pack())


def _back_button(poll_id: int) -> InlineKeyboardButton:
    return _button(texts.BTN_BACK_TO_LIST, BackToListCb(poll_id=poll_id))


def editor_kb(draft: dict[str, Any]) -> InlineKeyboardMarkup:
    def button(text: str, action: str) -> InlineKeyboardButton:
        return _button(text, EditorCb(draft_id=draft["id"], action=action))

    is_weekly = draft["schedule_type"] == ScheduleType.WEEKLY.value
    frequency = texts.BTN_WEEKLY if is_weekly else texts.BTN_ONCE
    save = texts.BTN_CREATE_COPY if draft["is_copy"] else texts.BTN_SAVE
    discard = texts.BTN_DISCARD_COPY if draft["is_copy"] else texts.BTN_DISCARD
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [button(texts.BTN_EDIT_QUESTION, "question"), button(texts.BTN_EDIT_OPTIONS, "options")],
            [button(texts.BTN_EDIT_DAY, "day"), button(texts.BTN_EDIT_TIME, "time")],
            [button(texts.BTN_FREQUENCY.format(value=frequency.lower()), "type")],
            [button(texts.BTN_ANON.format(value=yes_no(draft["is_anonymous"])), "anon")],
            [button(texts.BTN_MULTI.format(value=yes_no(draft["allows_multiple_answers"])), "multi")],
            [button(texts.BTN_EDIT_GROUPS, "groups")],
            [button(save, "save"), button(discard, "discard")],
        ]
    )


def editor_back_kb(draft_id: int, markup: InlineKeyboardMarkup | None = None) -> InlineKeyboardMarkup:
    """The given keyboard, if any, plus a row that returns to the editor menu."""
    rows = list(markup.inline_keyboard) if markup else []
    rows.append([_button(texts.BTN_BACK, EditorCb(draft_id=draft_id, action="back"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_to_list_kb(poll_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_back_button(poll_id)]])


def poll_list_kb(items: list[tuple[int, str]], page: int, pages: int, is_search: bool) -> InlineKeyboardMarkup:
    rows = [
        [_button(label, PollCardCb(poll_id=poll_id, action="show", expanded=False))] for poll_id, label in items
    ]
    if pages > 1:
        nav = [_button(f"{page + 1}/{pages}", ListCb(action="page", page=page))]
        if page > 0:
            nav.insert(0, _button("⬅️", ListCb(action="page", page=page - 1)))
        if page < pages - 1:
            nav.append(_button("➡️", ListCb(action="page", page=page + 1)))
        rows.append(nav)
    rows.append([_button(texts.BTN_SEARCH, ListCb(action="search"))])
    if is_search:
        rows.append([_button(texts.BTN_SEARCH_RESET, ListCb(action="reset"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_poll_confirm_kb(poll_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_CANCEL_YES, callback_data=CancelPollCb(poll_id=poll_id, step="yes"))
    builder.button(text=texts.BTN_CANCEL_NO, callback_data=CancelPollCb(poll_id=poll_id, step="no"))
    builder.adjust(2)
    return builder.as_markup()


class GroupPickCb(CallbackData, prefix="gp"):
    chat_id: int
    action: str  # toggle | all | next


class GroupReviewCb(CallbackData, prefix="gr"):
    chat_id: int
    action: str  # approve | reject


class GroupManageCb(CallbackData, prefix="gm"):
    chat_id: int
    step: str  # ask | yes | no


class AdminManageCb(CallbackData, prefix="am"):
    user_id: int
    step: str  # ask | yes | no


MAX_BUTTON_TITLE = 40


def _short(title: str) -> str:
    return title if len(title) <= MAX_BUTTON_TITLE else title[: MAX_BUTTON_TITLE - 1] + "…"


def group_pick_kb(
    groups: list[tuple[int, str]], selected: set[int], done_text: str = texts.BTN_NEXT
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for chat_id, title in groups:
        template = texts.BTN_GROUP_ON if chat_id in selected else texts.BTN_GROUP_OFF
        builder.button(
            text=template.format(title=_short(title)),
            callback_data=GroupPickCb(chat_id=chat_id, action="toggle"),
        )
    builder.button(text=texts.BTN_ALL_GROUPS, callback_data=GroupPickCb(chat_id=0, action="all"))
    builder.button(text=done_text, callback_data=GroupPickCb(chat_id=0, action="next"))
    builder.adjust(1)
    return builder.as_markup()


def group_review_kb(chat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_GROUP_APPROVE, callback_data=GroupReviewCb(chat_id=chat_id, action="approve"))
    builder.button(text=texts.BTN_GROUP_REJECT, callback_data=GroupReviewCb(chat_id=chat_id, action="reject"))
    builder.adjust(2)
    return builder.as_markup()


def group_manage_kb(chat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_GROUP_REMOVE, callback_data=GroupManageCb(chat_id=chat_id, step="ask"))
    return builder.as_markup()


def group_manage_confirm_kb(chat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_GROUP_REMOVE_YES, callback_data=GroupManageCb(chat_id=chat_id, step="yes"))
    builder.button(text=texts.BTN_GROUP_REMOVE_NO, callback_data=GroupManageCb(chat_id=chat_id, step="no"))
    builder.adjust(2)
    return builder.as_markup()


def admin_manage_kb(user_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_ADMIN_REMOVE, callback_data=AdminManageCb(user_id=user_id, step="ask"))
    return builder.as_markup()


def admin_manage_confirm_kb(user_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_ADMIN_REMOVE_YES, callback_data=AdminManageCb(user_id=user_id, step="yes"))
    builder.button(text=texts.BTN_ADMIN_REMOVE_NO, callback_data=AdminManageCb(user_id=user_id, step="no"))
    builder.adjust(2)
    return builder.as_markup()
