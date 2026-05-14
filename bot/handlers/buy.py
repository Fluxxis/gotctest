"""
/buy #<id> — buyer joins deal and initiates payment (even with 0 balance).
Notifies the seller immediately.
"""
from __future__ import annotations

import re

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import Message

from ..config import get_settings
from ..database import get_deal, session_scope, set_status, upsert_user
from ..models import DealStatus

router = Router(name="buy")
settings = get_settings()

BUY_RE = re.compile(r"^/buy\s*#?(\d+)$")


@router.message(Command("buy"))
async def cmd_buy(message: Message, bot: Bot) -> None:
    text = (message.text or "").strip()
    m = BUY_RE.match(text)
    if not m:
        await message.answer(
            "Использование: /buy #<id>\nПример: <code>/buy #42</code>"
        )
        return

    deal_id = int(m.group(1))

    async with session_scope() as s:
        await upsert_user(s, message.from_user)
        deal = await get_deal(s, deal_id)

        if not deal:
            await message.answer(f"Сделка #{deal_id} не найдена.")
            return

        if deal.status != DealStatus.OPEN:
            await message.answer(
                f"Сделка #{deal_id} недоступна для покупки (статус: {deal.status.value})."
            )
            return

        if deal.seller_id == message.from_user.id:
            await message.answer("Вы не можете купить свою же сделку.")
            return

        # Join as buyer — no balance check required
        deal.buyer_id = message.from_user.id
        await set_status(s, deal, DealStatus.AWAITING_PAYMENT)

        seller_id = deal.seller_id
        amount = deal.amount
        currency = deal.currency

    commission = round(amount * settings.COMMISSION_PERCENT / 100, 2)
    total = round(amount + commission, 2)

    # Notify seller
    try:
        await bot.send_message(
            seller_id,
            f"\U0001f514 <b>Покупатель зашёл в сделку #{deal_id}!</b>\n"
            f"Пользователь: @{message.from_user.username or message.from_user.full_name} "
            f"(<code>{message.from_user.id}</code>)\n"
            f"Ожидается оплата: {total} {currency}",
        )
    except Exception:
        pass

    # Notify admins
    for aid in settings.ADMIN_IDS:
        try:
            await bot.send_message(
                aid,
                f"[admin] Сделка #{deal_id}: покупатель {message.from_user.id} присоединился.",
            )
        except Exception:
            pass

    await message.answer(
        f"\u2705 Вы присоединились к сделке <b>#{deal_id}</b> как покупатель.\n\n"
        f"<b>К оплате:</b> {total} {currency}\n"
        f"(сумма {amount} + комиссия {commission})\n\n"
        f"<b>Реквизиты гаранта:</b>\n<code>{settings.GUARANTOR_WALLET}</code>\n\n"
        "Переведите средства и ожидайте подтверждения от администратора."
    )
