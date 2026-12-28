from collections.abc import Iterable, Mapping
from datetime import datetime
from zoneinfo import ZoneInfo

import texts
from database.repository import Poll, ScheduleType

MAX_LABEL_QUESTION = 40


def yes_no(value: bool) -> str:
    return texts.YES if value else texts.NO


def group_title(chat_id: int, title: str | None) -> str:
    return title or texts.GROUP_UNKNOWN.format(chat_id=chat_id)


def format_groups(chat_ids: Iterable[int], titles: Mapping[int, str]) -> str:
    return ", ".join(group_title(chat_id, titles.get(chat_id)) for chat_id in chat_ids)


def format_datetime(value: datetime, tz: ZoneInfo) -> str:
    local = value.astimezone(tz)
    return f"{texts.WEEKDAYS_SHORT[local.weekday()]}, {local:%d.%m.%Y %H:%M}"


def format_schedule(
    schedule_type: ScheduleType,
    day_of_week: int,
    time_of_day: str,
    run_at: datetime | None,
    tz: ZoneInfo,
) -> str:
    if schedule_type is ScheduleType.WEEKLY or run_at is None:
        return texts.SCHEDULE_WEEKLY.format(day=texts.WEEKDAYS_FULL[day_of_week], time=time_of_day)
    return texts.SCHEDULE_ONCE.format(date=format_datetime(run_at, tz))


def format_summary(
    question: str,
    options: list[str],
    is_anonymous: bool,
    allows_multiple_answers: bool,
    groups: str,
    schedule: str,
) -> str:
    option_lines = "\n".join(
        texts.OPTION_LINE.format(index=index, option=option) for index, option in enumerate(options, start=1)
    )
    return texts.SUMMARY.format(
        question=question,
        options=option_lines,
        anon=yes_no(is_anonymous),
        multi=yes_no(allows_multiple_answers),
        groups=groups,
        schedule=schedule,
    )


def _poll_schedule(poll: Poll, tz: ZoneInfo) -> str:
    return format_schedule(poll.schedule_type, poll.day_of_week, poll.time_of_day, poll.run_at, tz)


def format_poll_card(poll: Poll, tz: ZoneInfo, titles: Mapping[int, str]) -> str:
    card = texts.POLL_CARD.format(
        poll_id=poll.id,
        question=poll.question,
        schedule=_poll_schedule(poll, tz),
        groups=format_groups(poll.target_chat_ids, titles),
    )
    return f"{card}\n{texts.POLL_PAUSED}" if poll.is_paused else card


def poll_button_label(poll: Poll, tz: ZoneInfo) -> str:
    if poll.run_at is not None:
        local = poll.run_at.astimezone(tz)
        when = f"{texts.WEEKDAYS_SHORT[local.weekday()]} {local:%d.%m %H:%M}"
    else:
        when = f"{texts.WEEKDAYS_SHORT[poll.day_of_week]} {poll.time_of_day}"
    question = " ".join(poll.question.split())
    if len(question) > MAX_LABEL_QUESTION:
        question = question[: MAX_LABEL_QUESTION - 1] + "…"
    return f"{'⏸ ' if poll.is_paused else ''}{when} · {question}"


def format_poll_details(poll: Poll, tz: ZoneInfo, titles: Mapping[int, str], next_run: datetime | None) -> str:
    summary = format_summary(
        poll.question,
        poll.options,
        poll.is_anonymous,
        poll.allows_multiple_answers,
        format_groups(poll.target_chat_ids, titles),
        _poll_schedule(poll, tz),
    )
    if poll.is_paused:
        state = texts.POLL_PAUSED
    else:
        state = texts.NEXT_RUN.format(date=format_datetime(next_run, tz) if next_run else "—")
    return f"#{poll.id}\n{summary}\n{state}"
