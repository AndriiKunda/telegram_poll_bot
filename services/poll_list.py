"""Ordering and search for the poll list."""

from collections.abc import Iterable, Mapping

from database.repository import Poll

PAGE_SIZE = 10


def sort_polls(polls: Iterable[Poll]) -> list[Poll]:
    return sorted(polls, key=lambda poll: (poll.day_of_week, poll.time_of_day, poll.id))


def filter_polls(polls: Iterable[Poll], query: str, titles: Mapping[int, str]) -> list[Poll]:
    """Polls whose question or one group name contains every word of the query, ignoring case."""
    words = query.casefold().split()

    def matches(poll: Poll) -> bool:
        fields = [poll.question, *(titles.get(chat_id) or "" for chat_id in poll.target_chat_ids)]
        return any(all(word in field.casefold() for word in words) for field in fields)

    return [poll for poll in polls if matches(poll)]
