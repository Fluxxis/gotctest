"""Dispute handlers."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ..config import get_settings
from ..database import get_deal, open_dispute, session_scope, set_status
from ..models import DealStatus
from ..states import DisputeOpen

router = Router(name="disputes")
settings = get_settings()


@router.callback_query(F.data.startswith("deal:dispute:"))
async def cb_open_dispute(cb: CallbackQuery, state: FSMContext) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status not in (DealStatus.PAID, DealStatus.DELIVERED):
            await cb.answer("Спор невозможен", show_alert=True)
            return
        if cb.from_user.id not in (deal.seller_id, deal.buyer_id):
            await cb.answer("Вы не участник", show_alert=True)
            return
    await state.set_state(DisputeOpen.reason)
    await state.update_data(deal_id=deal_id)
    await cb.message.answer(f"Опишите причину спора по сделке #{deal_id}:")
    await cb.answer()


@router.message(DisputeOpen.reason)
async def fsm_reason(message: Message, state: FSMContext, bot: Bot) -> None:
    reason = (message.text or "").strip()
    if len(reason) < 5:
        await message.answer("Минимум 5 символов.")
        return
    data = await state.get_data()
    await state.clear()
    deal_id = int(data["deal_id"])

    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal:
            await message.answer("Сделка не найдена.")
            return
        await open_dispute(s, deal, opened_by=message.from_user.id, reason=reason)
        counterparty = deal.buyer_id if message.from_user.id == deal.seller_id else deal.seller_id

    await message.answer(f"Спор по сделке #{deal_id} открыт. Ожидайте решения.")
    if counterparty:
        try:
            await bot.send_message(counterparty, f"\u26a0\ufe0f Спор по сделке #{deal_id}.\nПричина: {reason}")
        except Exception:
            pass
    for aid in settings.ADMIN_IDS:
        try:
            await bot.send_message(aid, f"[admin] СПОР #{deal_id}\nОт: {message.from_user.id}\nПричина: {reason}\n/deal {deal_id}")
        except Exception:
            pass


@router.callback_query(F.data.startswith("dispute:refund:"))
async def cb_refund(cb: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(cb.from_user.id):
        await cb.answer("Только админ", show_alert=True)
        return
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.DISPUTED:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.CANCELLED)
        seller_id, buyer_id = deal.seller_id, deal.buyer_id
    if buyer_id:
        try:
            await bot.send_message(buyer_id, f"\u2705 Спор #{deal_id} решён в вашу пользу. Возврат.")
        except Exception:
            pass
    if seller_id:
        try:
            await bot.send_message(seller_id, f"Спор #{deal_id} решён в пользу покупателя.")
        except Exception:
            pass
    await cb.answer("Возврат покупателю")


@router.callback_query(F.data.startswith("dispute:release:"))
async def cb_release(cb: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(cb.from_user.id):
        await cb.answer("Только админ", show_alert=True)
        return
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.DISPUTED:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.COMPLETED)
        seller_id, buyer_id = deal.seller_id, deal.buyer_id
    if seller_id:
        try:
            await bot.send_message(seller_id, f"\u2705 Спор #{deal_id} решён в вашу пользу. Выплата.")
        except Exception:
            pass
    if buyer_id:
        try:
            await bot.send_message(buyer_id, f"Спор #{deal_id} решён в пользу продавца.")
        except Exception:
            pass
    await cb.answer("Выплата продавцу")
