"""Common handlers: /start (with photo), help, my_deals callback."""
from __future__ import annotations

from pathlib import Path

from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    Message,
)
from sqlalchemy import select

from ..config import get_settings
from ..database import get_deal, session_scope, upsert_user
from ..keyboards import start_kb
from ..models import Deal

router = Router(name="common")
settings = get_settings()

WELCOME_TEXT = (
    "<b>Добро пожаловать в Trustify Market</b>\n"
    "Безопасные сделки с гарантией\n\n"
    "\U0001f6e1 Защита от мошенников\n"
    "\U0001f4b2 Автоматическое удержание средств\n"
    "\U0001f4ca Прозрачная статистика\n"
    "\U0001f3a7 Поддержка 24/7\n"
    "\U0001f4d6 История сделок"
)

HELP_TEXT = (
    "<b>Команды:</b>\n"
    "/start — главное меню\n"
    "/new — создать сделку\n"
    "/buy &lt;id&gt; — присоединиться к сделке как покупатель\n"
    "/deals — мои сделки\n"
    "/deal &lt;id&gt; — открыть сделку\n"
    "/help — справка"
)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    async with session_scope() as s:
        await upsert_user(s, message.from_user)

    # deep-link: /start deal_<id>
    if command.args and command.args.startswith("deal_"):
        try:
            deal_id = int(command.args.removeprefix("deal_"))
        except ValueError:
            deal_id = None
        if deal_id:
            from .deals import render_deal
            async with session_scope() as s:
                deal = await get_deal(s, deal_id)
                if deal:
                    text, kb = await render_deal(s, deal, message.from_user.id, settings.is_admin(message.from_user.id))
                    await message.answer(text, reply_markup=kb)
                    return

    # Send welcome with photo
    photo_path: Path = settings.start_photo_path
    if photo_path.exists():
        await message.answer_photo(
            photo=FSInputFile(photo_path),
            caption=WELCOME_TEXT,
            reply_markup=start_kb(),
        )
    else:
        await message.answer(WELCOME_TEXT, reply_markup=start_kb())


@router.callback_query(F.data == "help")
async def cb_help(cb: CallbackQuery) -> None:
    await cb.message.answer(HELP_TEXT)
    await cb.answer()


@router.message(F.text == "/help")
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.callback_query(F.data == "my_deals")
async def cb_my_deals(cb: CallbackQuery) -> None:
    uid = cb.from_user.id
    async with session_scope() as s:
        q = await s.execute(
            select(Deal)
            .where((Deal.seller_id == uid) | (Deal.buyer_id == uid))
            .order_by(Deal.created_at.desc())
            .limit(20)
        )
        deals = q.scalars().all()

    if not deals:
        await cb.message.answer("У вас пока нет сделок.")
        await cb.answer()
        return

    lines = ["<b>Ваши сделки:</b>"]
    for d in deals:
        role = "продавец" if d.seller_id == uid else "покупатель"
        lines.append(f"#{d.id} · {d.title} · {d.amount} {d.currency} · {d.status.value} · {role}")
    lines.append("\nОткройте: /deal &lt;id&gt;")
    await cb.message.answer("\n".join(lines))
    await cb.answer()


@router.message(F.text == "/deals")
async def cmd_deals(message: Message) -> None:
    uid = message.from_user.id
    async with session_scope() as s:
        q = await s.execute(
            select(Deal)
            .where((Deal.seller_id == uid) | (Deal.buyer_id == uid))
            .order_by(Deal.created_at.desc())
            .limit(20)
        )
        deals = q.scalars().all()

    if not deals:
        await message.answer("У вас пока нет сделок. Создайте: /new")
        return

    lines = ["<b>Ваши сделки:</b>"]
    for d in deals:
        role = "продавец" if d.seller_id == uid else "покупатель"
        lines.append(f"#{d.id} · {d.title} · {d.amount} {d.currency} · {d.status.value} · {role}")
    lines.append("\n/deal &lt;id&gt; — подробнее")
    await message.answer("\n".join(lines))
