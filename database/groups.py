from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum

import aiosqlite


class GroupStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    REMOVED = "removed"


@dataclass(frozen=True, slots=True)
class Group:
    chat_id: int
    title: str
    status: GroupStatus
    added_by: int | None
    added_at: datetime


def _row_to_group(row: aiosqlite.Row) -> Group:
    return Group(
        chat_id=row["chat_id"],
        title=row["title"],
        status=GroupStatus(row["status"]),
        added_by=row["added_by"],
        added_at=datetime.fromisoformat(row["added_at"]),
    )


class GroupRepository:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def upsert(
        self,
        chat_id: int,
        title: str,
        status: GroupStatus,
        added_by: int | None,
        now: datetime,
    ) -> None:
        await self._conn.execute(
            """
            INSERT INTO groups (chat_id, title, status, added_by, added_at) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (chat_id) DO UPDATE SET
                title = excluded.title, status = excluded.status,
                added_by = excluded.added_by, added_at = excluded.added_at
            """,
            (chat_id, title, status.value, added_by, now.astimezone(timezone.utc).isoformat()),
        )
        await self._conn.commit()

    async def get(self, chat_id: int) -> Group | None:
        async with self._conn.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,)) as cursor:
            row = await cursor.fetchone()
        return _row_to_group(row) if row is not None else None

    async def list(self, statuses: Iterable[GroupStatus] = (GroupStatus.ACTIVE,)) -> list[Group]:
        values = [status.value for status in statuses]
        placeholders = ", ".join("?" for _ in values)
        async with self._conn.execute(
            f"SELECT * FROM groups WHERE status IN ({placeholders}) ORDER BY added_at, chat_id", values
        ) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_group(row) for row in rows]

    async def titles(self, chat_ids: Iterable[int]) -> dict[int, str]:
        ids = list(chat_ids)
        if not ids:
            return {}
        placeholders = ", ".join("?" for _ in ids)
        async with self._conn.execute(
            f"SELECT chat_id, title FROM groups WHERE chat_id IN ({placeholders})", ids
        ) as cursor:
            rows = await cursor.fetchall()
        return {row["chat_id"]: row["title"] for row in rows}

    async def set_status(
        self,
        chat_id: int,
        status: GroupStatus,
        *,
        expected_status: GroupStatus | None = None,
    ) -> bool:
        """Returns True if the status actually changed."""
        query = "UPDATE groups SET status = ? WHERE chat_id = ? AND status != ?"
        params: list[object] = [status.value, chat_id, status.value]
        if expected_status is not None:
            query += " AND status = ?"
            params.append(expected_status.value)
        cursor = await self._conn.execute(query, params)
        await self._conn.commit()
        return cursor.rowcount > 0

    async def set_title(self, chat_id: int, title: str) -> None:
        await self._conn.execute("UPDATE groups SET title = ? WHERE chat_id = ?", (title, chat_id))
        await self._conn.commit()

    async def migrate(self, old_chat_id: int, new_chat_id: int) -> None:
        """Move a group (and the polls targeting it) to its new supergroup id."""
        old = await self.get(old_chat_id)
        if old is None or old_chat_id == new_chat_id:
            return
        # NOTE(spec): members move to the supergroup together with the bot, so a group that was
        # marked removed while migrating is active again; a pending one stays pending.
        status = GroupStatus.PENDING if old.status is GroupStatus.PENDING else GroupStatus.ACTIVE
        if await self.get(new_chat_id) is None:
            await self._conn.execute(
                "UPDATE groups SET chat_id = ?, status = ? WHERE chat_id = ?",
                (new_chat_id, status.value, old_chat_id),
            )
        else:
            await self._conn.execute(
                "UPDATE OR IGNORE poll_groups SET chat_id = ? WHERE chat_id = ?", (new_chat_id, old_chat_id)
            )
            await self._conn.execute("DELETE FROM poll_groups WHERE chat_id = ?", (old_chat_id,))
            await self._conn.execute("DELETE FROM groups WHERE chat_id = ?", (old_chat_id,))
            await self._conn.execute(
                "UPDATE groups SET status = ?, title = CASE WHEN title = '' THEN ? ELSE title END WHERE chat_id = ?",
                (status.value, old.title, new_chat_id),
            )
        await self._conn.commit()
