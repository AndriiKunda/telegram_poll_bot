from dataclasses import dataclass
from datetime import datetime, timezone

import aiosqlite


@dataclass(frozen=True, slots=True)
class Admin:
    user_id: int
    name: str
    added_by: int
    added_at: datetime


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


class AdminRepository:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def is_admin(self, user_id: int) -> bool:
        async with self._conn.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone() is not None

    async def list_admins(self) -> list[Admin]:
        async with self._conn.execute("SELECT * FROM admins ORDER BY added_at, user_id") as cursor:
            rows = await cursor.fetchall()
        return [
            Admin(
                user_id=row["user_id"],
                name=row["name"],
                added_by=row["added_by"],
                added_at=datetime.fromisoformat(row["added_at"]),
            )
            for row in rows
        ]

    async def add_admin(self, user_id: int, name: str, added_by: int, now: datetime) -> None:
        await self._conn.execute(
            """
            INSERT INTO admins (user_id, name, added_by, added_at) VALUES (?, ?, ?, ?)
            ON CONFLICT (user_id) DO UPDATE SET name = excluded.name
            """,
            (user_id, name, added_by, _utc_iso(now)),
        )
        await self._conn.commit()

    async def remove_admin(self, user_id: int) -> bool:
        cursor = await self._conn.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        await self._conn.commit()
        return cursor.rowcount > 0

    async def create_invite(self, code: str, created_by: int, now: datetime, expires_at: datetime) -> None:
        await self._conn.execute(
            "INSERT INTO invites (code, created_by, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (code, created_by, _utc_iso(now), _utc_iso(expires_at)),
        )
        await self._conn.commit()

    async def use_invite(self, code: str, user_id: int, now: datetime) -> int | None:
        """Consume a valid invite. Returns the inviter's id, or None if unknown, used or expired."""
        async with self._conn.execute(
            "SELECT created_by, expires_at, used_by FROM invites WHERE code = ?", (code,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None or row["used_by"] is not None or datetime.fromisoformat(row["expires_at"]) <= now:
            return None
        cursor = await self._conn.execute(
            "UPDATE invites SET used_by = ?, used_at = ? WHERE code = ? AND used_by IS NULL",
            (user_id, _utc_iso(now), code),
        )
        await self._conn.commit()
        return int(row["created_by"]) if cursor.rowcount > 0 else None
