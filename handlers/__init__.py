from aiogram import Router

from handlers import admin_menu, admins, groups, poll_creation


def get_routers() -> list[Router]:
    # Order matters: group events, invites and owner commands, menu, creation FSM, fallback last.
    return [groups.router, admins.router, admin_menu.router, poll_creation.router, admin_menu.fallback_router]
