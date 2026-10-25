from aiogram import Router

from handlers import admin_menu, poll_creation


def get_routers() -> list[Router]:
    # Order matters: menu commands first, creation FSM next, fallback last.
    return [admin_menu.router, poll_creation.router, admin_menu.fallback_router]
