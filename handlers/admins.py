import secrets
from datetime import datetime, timedelta, timezone

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from database.admins import AdminRepository
from keyboards.inline import AdminManageCb, admin_manage_confirm_kb, admin_manage_kb, main_menu_kb
from middlewares.admin_only import INVITE_PREFIX
from services.access import AccessService, Role
from services.publisher import notify_admins

router = Router(name="admins")

INVITE_TTL = timedelta(hours=24)


@router.message(CommandStart(deep_link=True, magic=F.args.startswith(INVITE_PREFIX)))
async def start_with_invite(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    bot: Bot,
    admins: AdminRepository,
    access: AccessService,
) -> None:
    user = message.from_user
    if user is None:
        return
    await state.clear()
    if await access.role(user.id) is not None:
        await message.answer(texts.ALREADY_ADMIN, reply_markup=main_menu_kb())
        return

    now = datetime.now(timezone.utc)
    code = (command.args or "").removeprefix(INVITE_PREFIX)
    inviter = await admins.use_invite(code, user.id, now)
    if inviter is None:
        await message.answer(texts.INVITE_INVALID)
        return
    await admins.add_admin(user.id, user.full_name, inviter, now)
    await message.answer(f"{texts.INVITE_ACCEPTED}\n\n{texts.START}", reply_markup=main_menu_kb())
    name = f"{user.full_name} (@{user.username})" if user.username else user.full_name
    await notify_admins(bot, sorted(access.owner_ids), texts.ADMIN_JOINED.format(name=name))


@router.message(Command("invite"))
async def cmd_invite(message: Message, role: Role, bot: Bot, admins: AdminRepository) -> None:
    if role is not Role.OWNER or message.from_user is None:
        await message.answer(texts.OWNER_ONLY)
        return
    now = datetime.now(timezone.utc)
    code = secrets.token_urlsafe(9)
    await admins.create_invite(code, message.from_user.id, now, now + INVITE_TTL)
    me = await bot.me()
    link = f"https://t.me/{me.username}?start={INVITE_PREFIX}{code}"
    await message.answer(texts.INVITE_CREATED.format(hours=int(INVITE_TTL.total_seconds() // 3600), link=link))


@router.message(Command("admins"))
async def cmd_admins(message: Message, role: Role, admins: AdminRepository, access: AccessService) -> None:
    if role is not Role.OWNER:
        await message.answer(texts.OWNER_ONLY)
        return
    owners = ", ".join(str(owner_id) for owner_id in sorted(access.owner_ids))
    items = await admins.list_admins()
    await message.answer(texts.ADMINS_HEADER.format(owners=owners) + ("" if items else f"\n{texts.NO_ADMINS}"))
    for admin in items:
        await message.answer(
            texts.ADMIN_CARD.format(name=admin.name, user_id=admin.user_id),
            reply_markup=admin_manage_kb(admin.user_id),
        )


@router.callback_query(AdminManageCb.filter())
async def cb_manage_admin(
    callback: CallbackQuery,
    callback_data: AdminManageCb,
    role: Role,
    admins: AdminRepository,
) -> None:
    message = callback.message
    if role is not Role.OWNER:
        await callback.answer(texts.OWNER_ONLY, show_alert=True)
        return
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    user_id = callback_data.user_id
    if callback_data.step == "ask":
        await message.edit_reply_markup(reply_markup=admin_manage_confirm_kb(user_id))
    elif callback_data.step == "no":
        await message.edit_reply_markup(reply_markup=admin_manage_kb(user_id))
    elif callback_data.step == "yes":
        removed = await admins.remove_admin(user_id)
        status_line = texts.ADMIN_REMOVED if removed else texts.ADMIN_NOT_FOUND
        await message.edit_text(f"{message.text}\n\n{status_line}", reply_markup=None)
    await callback.answer()
