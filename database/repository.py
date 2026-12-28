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
    target_chat_ids: list[int]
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
    target_chat_ids: list[int]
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
    is_paused: bool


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


def _row_to_poll(row: aiosqlite.Row, target_chat_ids: list[int]) -> Poll:
    return Poll(
        id=row["id"],
        target_chat_ids=target_chat_ids,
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
        is_paused=bool(row["is_paused"]),
    )


class PollRepository:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def create_poll(self, poll: NewPoll, now: datetime) -> int:
        if not poll.target_chat_ids:
            raise ValueError("a poll needs at least one target group")
        cursor = await self._conn.execute(
            """
            INSERT INTO polls (
                question, options, is_anonymous, allows_multiple_answers,
                schedule_type, day_of_week, time_of_day, run_at, status, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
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
        poll_id = cursor.lastrowid
        assert poll_id is not None
        await self._conn.executemany(
            "INSERT INTO poll_groups (poll_id, chat_id) VALUES (?, ?)",
            [(poll_id, chat_id) for chat_id in dict.fromkeys(poll.target_chat_ids)],
        )
        await self._conn.commit()
        return poll_id

    async def update_poll(self, poll_id: int, poll: NewPoll) -> bool:
        """Replace the content of an active poll. Returns False if it is no longer active."""
        if not poll.target_chat_ids:
            raise ValueError("a poll needs at least one target group")
        try:
            # One-time polls can't be paused, so switching to one also resumes the poll.
            cursor = await self._conn.execute(
                """
                UPDATE polls SET
                    question = ?, options = ?, is_anonymous = ?, allows_multiple_answers = ?,
                    schedule_type = ?, day_of_week = ?, time_of_day = ?, run_at = ?,
                    is_paused = CASE WHEN ? THEN is_paused ELSE 0 END
                WHERE id = ? AND status = ?
                """,
                (
                    poll.question,
                    json.dumps(poll.options, ensure_ascii=False),
                    int(poll.is_anonymous),
                    int(poll.allows_multiple_answers),
                    poll.schedule_type.value,
                    poll.day_of_week,
                    poll.time_of_day,
                    _to_iso(poll.run_at),
                    int(poll.schedule_type is ScheduleType.WEEKLY),
                    poll_id,
                    PollStatus.ACTIVE.value,
                ),
            )
            if cursor.rowcount == 0:
                await self._conn.rollback()
                return False
            await self._conn.execute("DELETE FROM poll_groups WHERE poll_id = ?", (poll_id,))
            await self._conn.executemany(
                "INSERT INTO poll_groups (poll_id, chat_id) VALUES (?, ?)",
                [(poll_id, chat_id) for chat_id in dict.fromkeys(poll.target_chat_ids)],
            )
        except Exception:
            await self._conn.rollback()
            raise
        await self._conn.commit()
        return True

    async def _targets(self, poll_ids: list[int]) -> dict[int, list[int]]:
        targets: dict[int, list[int]] = {poll_id: [] for poll_id in poll_ids}
        if not poll_ids:
            return targets
        placeholders = ", ".join("?" for _ in poll_ids)
        async with self._conn.execute(
            f"SELECT poll_id, chat_id FROM poll_groups WHERE poll_id IN ({placeholders}) ORDER BY rowid",
            poll_ids,
        ) as cursor:
            for row in await cursor.fetchall():
                targets[row["poll_id"]].append(row["chat_id"])
        return targets

    async def get_poll(self, poll_id: int) -> Poll | None:
        async with self._conn.execute("SELECT * FROM polls WHERE id = ?", (poll_id,)) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        targets = await self._targets([poll_id])
        return _row_to_poll(row, targets[poll_id])

    async def list_active(self) -> list[Poll]:
        async with self._conn.execute(
            "SELECT * FROM polls WHERE status = ? ORDER BY id", (PollStatus.ACTIVE.value,)
        ) as cursor:
            rows = await cursor.fetchall()
        targets = await self._targets([row["id"] for row in rows])
        return [_row_to_poll(row, targets[row["id"]]) for row in rows]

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

    async def set_paused(self, poll_id: int, paused: bool) -> bool:
        """Pause or resume an active weekly poll. Returns False if the poll can't be paused."""
        cursor = await self._conn.execute(
            "UPDATE polls SET is_paused = ? WHERE id = ? AND status = ? AND schedule_type = ?",
            (int(paused), poll_id, PollStatus.ACTIVE.value, ScheduleType.WEEKLY.value),
        )
        await self._conn.commit()
        return cursor.rowcount > 0

    async def record_send(
        self,
        poll_id: int,
        chat_id: int,
        message_id: int,
        sent_at: datetime,
    ) -> None:
        sent_at_iso = _utc_iso(sent_at)
        await self._conn.execute(
            "INSERT INTO poll_sends (poll_id, chat_id, message_id, sent_at) VALUES (?, ?, ?, ?)",
            (poll_id, chat_id, message_id, sent_at_iso),
        )
        await self._conn.execute("UPDATE polls SET last_sent_at = ? WHERE id = ?", (sent_at_iso, poll_id))
        await self._conn.commit()

    async def record_error(
        self,
        poll_id: int,
        error: str | None,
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
