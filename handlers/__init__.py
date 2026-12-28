from aiogram import Router

from handlers import admin_menu, admins, groups, poll_creation, poll_editor, poll_list


def get_routers() -> list[Router]:
    # Order matters: group events, invites and owner commands, menu, poll list, creation FSM, editor, fallback last.
    return [
        groups.router,
        admins.router,
        admin_menu.router,
        poll_list.router,
        poll_creation.router,
        poll_editor.router,
        admin_menu.fallback_router,
    ]
