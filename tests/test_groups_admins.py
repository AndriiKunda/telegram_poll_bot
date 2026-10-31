from datetime import timedelta

from database import AdminRepository, GroupRepository, GroupStatus, NewPoll, PollRepository, ScheduleType
from services.access import AccessService, Role
from tests.conftest import GROUP_A, GROUP_B, NOW

NEW_ID = -1003333333333


def weekly_poll(*chat_ids: int) -> NewPoll:
    return NewPoll(
        target_chat_ids=list(chat_ids),
        question="Q",
        options=["a", "b"],
        is_anonymous=True,
        allows_multiple_answers=False,
        schedule_type=ScheduleType.WEEKLY,
        day_of_week=0,
        time_of_day="10:00",
        run_at=None,
        created_by=1,
    )


class TestGroups:
    async def test_list_and_statuses(self, groups: GroupRepository) -> None:
        await groups.upsert(-7, "Pending", GroupStatus.PENDING, 5, NOW)
        assert [g.chat_id for g in await groups.list()] == [GROUP_A, GROUP_B]
        everything = await groups.list([GroupStatus.ACTIVE, GroupStatus.PENDING])
        assert [g.chat_id for g in everything] == [GROUP_A, GROUP_B, -7]

    async def test_set_status_reports_change(self, groups: GroupRepository) -> None:
        assert await groups.set_status(GROUP_A, GroupStatus.REMOVED)
        assert not await groups.set_status(GROUP_A, GroupStatus.REMOVED)
        assert not await groups.set_status(GROUP_A, GroupStatus.ACTIVE, expected_status=GroupStatus.PENDING)
        group = await groups.get(GROUP_A)
        assert group is not None and group.status is GroupStatus.REMOVED

    async def test_readd_reactivates(self, groups: GroupRepository) -> None:
        await groups.set_status(GROUP_A, GroupStatus.REMOVED)
        await groups.upsert(GROUP_A, "Нова назва", GroupStatus.ACTIVE, 222, NOW)
        group = await groups.get(GROUP_A)
        assert group is not None and group.status is GroupStatus.ACTIVE and group.title == "Нова назва"

    async def test_titles_and_rename(self, groups: GroupRepository) -> None:
        await groups.set_title(GROUP_B, "Б2")
        assert await groups.titles([GROUP_A, GROUP_B, -999]) == {GROUP_A: "Група А", GROUP_B: "Б2"}
        assert await groups.titles([]) == {}

    async def test_migrate_moves_poll_targets(self, groups: GroupRepository, repo: PollRepository) -> None:
        poll_id = await repo.create_poll(weekly_poll(GROUP_A, GROUP_B), NOW)
        await groups.set_status(GROUP_B, GroupStatus.REMOVED)
        await groups.migrate(GROUP_B, NEW_ID)
        poll = await repo.get_poll(poll_id)
        assert poll is not None and poll.target_chat_ids == [GROUP_A, NEW_ID]
        assert await groups.get(GROUP_B) is None
        migrated = await groups.get(NEW_ID)
        assert migrated is not None and migrated.title == "Група Б" and migrated.status is GroupStatus.ACTIVE

    async def test_migrate_into_existing_group(self, groups: GroupRepository, repo: PollRepository) -> None:
        await groups.upsert(NEW_ID, "", GroupStatus.ACTIVE, None, NOW)
        both = await repo.create_poll(weekly_poll(GROUP_B, NEW_ID), NOW)
        only_old = await repo.create_poll(weekly_poll(GROUP_B), NOW)
        await groups.migrate(GROUP_B, NEW_ID)
        both_poll = await repo.get_poll(both)
        old_poll = await repo.get_poll(only_old)
        assert both_poll is not None and both_poll.target_chat_ids == [NEW_ID]
        assert old_poll is not None and old_poll.target_chat_ids == [NEW_ID]
        merged = await groups.get(NEW_ID)
        assert merged is not None and merged.title == "Група Б"
        assert await groups.get(GROUP_B) is None

    async def test_migrate_unknown_is_noop(self, groups: GroupRepository) -> None:
        await groups.migrate(-404, NEW_ID)
        assert await groups.get(NEW_ID) is None


class TestAdmins:
    async def test_add_list_remove(self, admins: AdminRepository) -> None:
        assert not await admins.is_admin(5)
        await admins.add_admin(5, "Оля", 1, NOW)
        await admins.add_admin(5, "Оля К.", 1, NOW)  # re-adding only updates the name
        assert await admins.is_admin(5)
        assert [(a.user_id, a.name) for a in await admins.list_admins()] == [(5, "Оля К.")]
        assert await admins.remove_admin(5)
        assert not await admins.remove_admin(5)
        assert not await admins.is_admin(5)

    async def test_invite_single_use(self, admins: AdminRepository) -> None:
        await admins.create_invite("abc", 1, NOW, NOW + timedelta(hours=24))
        assert await admins.use_invite("abc", 5, NOW + timedelta(hours=1)) == 1
        assert await admins.use_invite("abc", 6, NOW + timedelta(hours=1)) is None

    async def test_invite_expired_or_unknown(self, admins: AdminRepository) -> None:
        await admins.create_invite("old", 1, NOW, NOW + timedelta(hours=24))
        assert await admins.use_invite("old", 5, NOW + timedelta(hours=24)) is None
        assert await admins.use_invite("nope", 5, NOW) is None

    async def test_access_roles(self, admins: AdminRepository) -> None:
        access = AccessService(frozenset({1, 2}), admins)
        await admins.add_admin(5, "Оля", 1, NOW)
        assert await access.role(1) is Role.OWNER
        assert await access.role(5) is Role.ADMIN
        assert await access.role(9) is None
        assert await access.admin_ids() == [1, 2, 5]
