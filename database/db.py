from pathlib import Path

import aiosqlite

SCHEMA = """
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


async def init_db(conn: aiosqlite.Connection) -> None:
    await conn.executescript(SCHEMA)
    await conn.commit()


async def connect(db_path: str) -> aiosqlite.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = await aiosqlite.connect(db_path)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON")
    await init_db(conn)
    return conn
