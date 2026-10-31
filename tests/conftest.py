from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite
import pytest

from database import AdminRepository, GroupRepository, GroupStatus, PollRepository, connect

NOW = datetime(2026, 10, 21, 9, 0, tzinfo=timezone.utc)
GROUP_A = -1001111111111
GROUP_B = -2222222222


@pytest.fixture
async def conn(tmp_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    connection = await connect(str(tmp_path / "nested" / "bot.db"))
    yield connection
    await connection.close()


@pytest.fixture
def repo(conn: aiosqlite.Connection) -> PollRepository:
    return PollRepository(conn)


@pytest.fixture
async def groups(conn: aiosqlite.Connection) -> GroupRepository:
    repository = GroupRepository(conn)
    await repository.upsert(GROUP_A, "Група А", GroupStatus.ACTIVE, 111, NOW)
    await repository.upsert(GROUP_B, "Група Б", GroupStatus.ACTIVE, 111, NOW)
    return repository


@pytest.fixture
def admins(conn: aiosqlite.Connection) -> AdminRepository:
    return AdminRepository(conn)
