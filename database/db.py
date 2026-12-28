from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS polls (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    target_chat_id          INTEGER NOT NULL,
    question                TEXT    NOT NULL,
    options                 TEXT    NOT NULL,
    is_anonymous            INTEGER NOT NULL DEFAULT 1,
    allows_multiple_answers INTEGER NOT NULL DEFAULT 0,
    schedule_type           TEXT    NOT NULL CHECK (schedule_type IN ('once', 'weekly')),
    day_of_week             INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
    time_of_day             TEXT    NOT NULL,
    run_at                  TEXT,
    status                  TEXT    NOT NULL DEFAULT 'active'
                                    CHECK (status IN ('active', 'done', 'cancelled', 'failed')),
    created_by              INTEGER NOT NULL,
    created_at              TEXT    NOT NULL,
    last_sent_at            TEXT,
    last_error              TEXT
);

CREATE TABLE IF NOT EXISTS poll_sends (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    poll_id     INTEGER NOT NULL REFERENCES polls(id),
    chat_id     INTEGER NOT NULL,
    message_id  INTEGER NOT NULL,
    sent_at     TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_polls_status ON polls(status);
"""

SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS groups (
    chat_id  INTEGER PRIMARY KEY,
    title    TEXT    NOT NULL,
    status   TEXT    NOT NULL CHECK (status IN ('pending', 'active', 'removed')),
    added_by INTEGER,
    added_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS poll_groups (
    poll_id INTEGER NOT NULL REFERENCES polls(id),
    chat_id INTEGER NOT NULL REFERENCES groups(chat_id) ON UPDATE CASCADE,
    PRIMARY KEY (poll_id, chat_id)
);

CREATE TABLE IF NOT EXISTS admins (
    user_id  INTEGER PRIMARY KEY,
    name     TEXT    NOT NULL,
    added_by INTEGER NOT NULL,
    added_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS invites (
    code       TEXT    PRIMARY KEY,
    created_by INTEGER NOT NULL,
    created_at TEXT    NOT NULL,
    expires_at TEXT    NOT NULL,
    used_by    INTEGER,
    used_at    TEXT
);
"""

SCHEMA_VERSION = 3


async def _user_version(conn: aiosqlite.Connection) -> int:
    async with conn.execute("PRAGMA user_version") as cursor:
        row = await cursor.fetchone()
    return int(row[0]) if row else 0


async def _poll_columns(conn: aiosqlite.Connection) -> set[str]:
    async with conn.execute("PRAGMA table_info(polls)") as cursor:
        return {row[1] for row in await cursor.fetchall()}


async def _migrate_to_v2(conn: aiosqlite.Connection) -> None:
    await conn.executescript(SCHEMA_V2)
    if "target_chat_id" in await _poll_columns(conn):
        now = datetime.now(timezone.utc).isoformat()
        await conn.execute(
            """
            INSERT OR IGNORE INTO groups (chat_id, title, status, added_by, added_at)
            SELECT DISTINCT target_chat_id, '', 'active', NULL, ? FROM polls
            """,
            (now,),
        )
        await conn.execute("INSERT OR IGNORE INTO poll_groups (poll_id, chat_id) SELECT id, target_chat_id FROM polls")
        await conn.execute("ALTER TABLE polls DROP COLUMN target_chat_id")
    await conn.execute("PRAGMA user_version = 2")


async def _migrate_to_v3(conn: aiosqlite.Connection) -> None:
    if "is_paused" not in await _poll_columns(conn):
        await conn.execute("ALTER TABLE polls ADD COLUMN is_paused INTEGER NOT NULL DEFAULT 0")
    await conn.execute("PRAGMA user_version = 3")


async def init_db(conn: aiosqlite.Connection) -> None:
    await conn.executescript(SCHEMA_V1)
    if await _user_version(conn) < 2:
        await _migrate_to_v2(conn)
    if await _user_version(conn) < 3:
        await _migrate_to_v3(conn)
    await conn.commit()


async def connect(db_path: str) -> aiosqlite.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = await aiosqlite.connect(db_path)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON")
    await init_db(conn)
    return conn
