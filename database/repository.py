import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum

import aiosqlite


class ScheduleType(StrEnum):
    ONCE = "once"
    WEEKLY = "weekly"


class PollStatus(StrEnum):
    ACTIVE = "active"
    DONE = "done"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class NewPoll:
    target_chat_id: int
    question: str
    options: list[str]
    is_anonymous: bool
    allows_multiple_answers: bool
    schedule_type: ScheduleType
    day_of_week: int
    time_of_day: str
    run_at: datetime | None
    created_by: int


@dataclass(frozen=True, slots=True)
class Poll:
    id: int
    target_chat_id: int
    question: str
    options: list[str]
    is_anonymous: bool
    allows_multiple_answers: bool
    schedule_type: ScheduleType
    day_of_week: int
    time_of_day: str
    run_at: datetime | None
    status: PollStatus
    created_by: int
    created_at: datetime
    last_sent_at: datetime | None
    last_error: str | None


def _to_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("naive datetime is not allowed")
    return value.isoformat()


def _utc_iso(value: datetime) -> str:
    return _to_iso(value.astimezone(timezone.utc))


def _from_iso(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value is not None else None


def _row_to_poll(row: aiosqlite.Row) -> Poll:
    return Poll(
        id=row["id"],
        target_chat_id=row["target_chat_id"],
        question=row["question"],
        options=json.loads(row["options"]),
        is_anonymous=bool(row["is_anonymous"]),
        allows_multiple_answers=bool(row["allows_multiple_answers"]),
        schedule_type=ScheduleType(row["schedule_type"]),
        day_of_week=row["day_of_week"],
        time_of_day=row["time_of_day"],
        run_at=_from_iso(row["run_at"]),
        status=PollStatus(row["status"]),
        created_by=row["created_by"],
        created_at=datetime.fromisoformat(row["created_at"]),
        last_sent_at=_from_iso(row["last_sent_at"]),
        last_error=row["last_error"],
    )


class PollRepository:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def create_poll(self, poll: NewPoll, now: datetime) -> int:
        cursor = await self._conn.execute(
            """
            INSERT INTO polls (
                target_chat_id, question, options, is_anonymous, allows_multiple_answers,
                schedule_type, day_of_week, time_of_day, run_at, status, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                poll.target_chat_id,
                poll.question,
                json.dumps(poll.options, ensure_ascii=False),
                int(poll.is_anonymous),
                int(poll.allows_multiple_answers),
                poll.schedule_type.value,
                poll.day_of_week,
                poll.time_of_day,
                _to_iso(poll.run_at),
                PollStatus.ACTIVE.value,
                poll.created_by,
                _utc_iso(now),
            ),
        )
        await self._conn.commit()
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    async def get_poll(self, poll_id: int) -> Poll | None:
        async with self._conn.execute("SELECT * FROM polls WHERE id = ?", (poll_id,)) as cursor:
            row = await cursor.fetchone()
        return _row_to_poll(row) if row is not None else None

    async def list_active(self) -> list[Poll]:
        async with self._conn.execute(
            "SELECT * FROM polls WHERE status = ? ORDER BY id", (PollStatus.ACTIVE.value,)
        ) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_poll(row) for row in rows]

    async def update_status(
        self,
        poll_id: int,
        status: PollStatus,
        *,
        expected_status: PollStatus | None = None,
    ) -> bool:
        query = "UPDATE polls SET status = ? WHERE id = ?"
        params: list[object] = [status.value, poll_id]
        if expected_status is not None:
            query += " AND status = ?"
            params.append(expected_status.value)
        cursor = await self._conn.execute(query, params)
        await self._conn.commit()
        return cursor.rowcount > 0

    async def record_send(
        self,
        poll_id: int,
        chat_id: int,
        message_id: int,
        sent_at: datetime,
        *,
        new_status: PollStatus | None = None,
    ) -> None:
        sent_at_iso = _utc_iso(sent_at)
        await self._conn.execute(
            "INSERT INTO poll_sends (poll_id, chat_id, message_id, sent_at) VALUES (?, ?, ?, ?)",
            (poll_id, chat_id, message_id, sent_at_iso),
        )
        await self._conn.execute(
            "UPDATE polls SET last_sent_at = ?, last_error = NULL, status = COALESCE(?, status) WHERE id = ?",
            (sent_at_iso, new_status.value if new_status else None, poll_id),
        )
        await self._conn.commit()

    async def record_error(
        self,
        poll_id: int,
        error: str,
        *,
        new_status: PollStatus | None = None,
    ) -> None:
        await self._conn.execute(
            "UPDATE polls SET last_error = ?, status = COALESCE(?, status) WHERE id = ?",
            (error, new_status.value if new_status else None, poll_id),
        )
        await self._conn.commit()

    async def count_sends(self, poll_id: int) -> int:
        async with self._conn.execute(
            "SELECT COUNT(*) FROM poll_sends WHERE poll_id = ?", (poll_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return int(row[0]) if row else 0
