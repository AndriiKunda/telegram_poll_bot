"""Validation of admin input. Error messages come from ``texts``.

NOTE(spec): the spec does not name a module for validation; it lives here next to
scheduling.py and is covered by tests/test_validation.py.
"""

import re
from datetime import time

import texts

QUESTION_MAX_LENGTH = 300
OPTION_MAX_LENGTH = 100
MIN_OPTIONS = 2

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


class ValidationError(ValueError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def validate_question(text: str | None) -> str:
    question = (text or "").strip()
    if not question:
        raise ValidationError(texts.ERR_QUESTION_EMPTY)
    if len(question) > QUESTION_MAX_LENGTH:
        raise ValidationError(
            texts.ERR_QUESTION_TOO_LONG.format(length=len(question), max_length=QUESTION_MAX_LENGTH)
        )
    return question


def validate_options(text: str | None, max_options: int) -> list[str]:
    options = [line.strip() for line in (text or "").splitlines()]
    options = [option for option in options if option]
    if len(options) < MIN_OPTIONS:
        raise ValidationError(texts.ERR_OPTIONS_TOO_FEW.format(min_options=MIN_OPTIONS, count=len(options)))
    if len(options) > max_options:
        raise ValidationError(texts.ERR_OPTIONS_TOO_MANY.format(count=len(options), max_options=max_options))
    seen: set[str] = set()
    for index, option in enumerate(options, start=1):
        if len(option) > OPTION_MAX_LENGTH:
            raise ValidationError(
                texts.ERR_OPTION_TOO_LONG.format(index=index, length=len(option), max_length=OPTION_MAX_LENGTH)
            )
        key = option.casefold()
        if key in seen:
            raise ValidationError(texts.ERR_OPTION_DUPLICATE.format(option=option))
        seen.add(key)
    return options


def parse_time(text: str | None) -> time:
    """Accept 24-hour 'HH:MM' or 'H:MM'."""
    match = _TIME_RE.match((text or "").strip())
    if match is None:
        raise ValidationError(texts.ERR_TIME_FORMAT)
    return time(int(match.group(1)), int(match.group(2)))
