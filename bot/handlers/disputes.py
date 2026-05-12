"""Dispute handlers: opening dispute + admin resolution."""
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
            await cb.answer("Спор нельзя открыть на текущем статусе", show_alert=True)
            return
        if cb.from_user.id not in (deal.seller_id, deal.buyer_id):
            await cb.answer("Вы не участник сделки", show_alert=True)
            return

    await state.set_state(DisputeOpen.reason)
    await state.update_data(deal_id=deal_id)
    await cb.message.answer(
        f"Опишите причину спора по сделке #{deal_id} (одним сообщением):"
    )
    await cb.answer()


@router.message(DisputeOpen.reason)
async def dispute_reason(message: Message, state: FSMContext, bot: Bot) -> None:
    reason = (message.text or "").strip()
    if len(reason) < 5:
        await message.answer("Слишком короткое описание. Минимум 5 символов.")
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
        counterparty = (
            deal.buyer_id if message.from_user.id == deal.seller_id else deal.seller_id
        )

    await message.answer(f"Спор по сделке #{deal_id} открыт. Ожидайте решения гаранта.")

    if counterparty:
        try:
            await bot.send_message(
                counterparty,
                f"По сделке #{deal_id} открыт спор.\nПричина: <i>{reason}</i>",
            )
        except Exception:
            pass

    for admin_id in settings.ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"[admin] СПОР по сделке #{deal_id}\n"
                f"От: <code>{message.from_user.id}</code>\n"
                f"Причина: {reason}\n\n"
                f"Используйте /deal {deal_id} чтобы принять решение.",
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("dispute:refund:"))
async def cb_refund(cb: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(cb.from_user.id):
        await cb.answer("Только для администратора", show_alert=True)
        return
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.DISPUTED:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.CANCELLED)
        seller_id, buyer_id, amount, currency = (
            deal.seller_id, deal.buyer_id, deal.amount, deal.currency,
        )

    for uid, text in (
        (buyer_id, f"Спор по сделке #{deal_id} решён в вашу пользу. Возврат {amount} {currency}."),
        (seller_id, f"Спор по сделке #{deal_id} решён в пользу покупателя. Возврат средств."),
    ):
        if uid:
            try:
                await bot.send_message(uid, text)
            except Exception:
                pass
    await cb.answer("Решено: возврат покупателю")


@router.callback_query(F.data.startswith("dispute:release:"))
async def cb_release(cb: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(cb.from_user.id):
        await cb.answer("Только для администратора", show_alert=True)
        return
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.DISPUTED:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.COMPLETED)
        seller_id, buyer_id, amount, currency = (
            deal.seller_id, deal.buyer_id, deal.amount, deal.currency,
        )

    for uid, text in (
        (seller_id, f"Спор по сделке #{deal_id} решён в вашу пользу. Средства {amount} {currency} будут выплачены."),
        (buyer_id, f"Спор по сделке #{deal_id} решён в пользу продавца."),
    ):
        if uid:
            try:
                await bot.send_message(uid, text)
            except Exception:
                pass
    await cb.answer("Решено: выплата продавцу")
