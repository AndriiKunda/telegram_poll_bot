from enum import StrEnum

from database.admins import AdminRepository


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"


class AccessService:
    def __init__(self, owner_ids: frozenset[int], admins: AdminRepository) -> None:
        self.owner_ids = owner_ids
        self._admins = admins

    async def role(self, user_id: int) -> Role | None:
        if user_id in self.owner_ids:
            return Role.OWNER
        if await self._admins.is_admin(user_id):
            return Role.ADMIN
        return None

    async def admin_ids(self) -> list[int]:
        """Everyone who should get notifications: owners and admins."""
        admins = await self._admins.list_admins()
        return sorted(self.owner_ids | {admin.user_id for admin in admins})
