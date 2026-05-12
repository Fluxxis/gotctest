"""Common handlers: /start, help, main menu buttons."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message
from sqlalchemy import select

from ..config import get_settings
from ..database import session_scope, upsert_user
from ..keyboards import main_menu
from ..models import Deal
from .deals import render_deal

router = Router(name="common")
settings = get_settings()


WELCOME = (
    "<b>Добро пожаловать в OTK Гарант</b>\n\n"
    "Я выступаю посредником между <b>продавцом</b> и <b>покупателем</b>:\n"
    "1. Продавец создаёт сделку и делится ссылкой\n"
    "2. Покупатель присоединяется и переводит средства гаранту\n"
    "3. Продавец передаёт товар/услугу\n"
    "4. Покупатель подтверждает — средства уходят продавцу\n\n"
    f"Комиссия сервиса: <b>{settings.COMMISSION_PERCENT}%</b>\n\n"
    "Откройте меню ниже или Web App для удобной работы."
)


HELP = (
    "<b>Команды:</b>\n"
    "/start — главное меню\n"
    "/new — создать сделку\n"
    "/deals — мои сделки\n"
    "/deal &lt;id&gt; — открыть сделку по ID\n"
    "/help — эта справка\n\n"
    "Все действия по сделке доступны в карточке сделки."
)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    async with session_scope() as s:
        await upsert_user(s, message.from_user)

    # deep-link /start deal_<id>
    if command.args and command.args.startswith("deal_"):
        try:
            deal_id = int(command.args.removeprefix("deal_"))
        except ValueError:
            deal_id = None
        if deal_id:
            async with session_scope() as s:
                deal = await s.get(Deal, deal_id)
                if deal:
                    text, kb = await render_deal(
                        s, deal, message.from_user.id, settings.is_admin(message.from_user.id)
                    )
                    await message.answer(text, reply_markup=kb)
                    return

    await message.answer(WELCOME, reply_markup=main_menu())


@router.message(F.text == "Помощь")
@router.message(F.text == "/help")
async def cmd_help(message: Message) -> None:
    await message.answer(HELP)


@router.message(F.text == "Мои сделки")
@router.message(F.text == "/deals")
async def cmd_my_deals(message: Message) -> None:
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
        await message.answer("У вас пока нет сделок. Нажмите <b>Создать сделку</b>.")
        return

    lines = ["<b>Ваши последние сделки:</b>"]
    for d in deals:
        role = "продавец" if d.seller_id == uid else "покупатель"
        lines.append(f"#{d.id} · {d.title} · {d.amount} {d.currency} · {d.status.value} · {role}")
    lines.append("\nОткройте сделку: /deal &lt;id&gt;")
    await message.answer("\n".join(lines))
