"""Deal lifecycle: create / join / pay / deliver / complete / cancel."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import create_deal, get_deal, session_scope, set_status, upsert_user
from ..keyboards import confirm_deal_kb, deal_actions_kb, share_deal_kb
from ..models import Deal, DealStatus
from ..states import DealCreate

router = Router(name="deals")
settings = get_settings()


def _commission(amount: float) -> float:
    return round(amount * settings.COMMISSION_PERCENT / 100, 2)


def _total(amount: float) -> float:
    return round(amount + _commission(amount), 2)


async def render_deal(
    session: AsyncSession, deal: Deal, viewer_id: int, is_admin: bool
) -> tuple[str, InlineKeyboardMarkup]:
    commission = _commission(deal.amount)
    total = _total(deal.amount)
    buyer_str = str(deal.buyer_id) if deal.buyer_id else "—"

    text = (
        f"<b>Сделка #{deal.id}</b> [{deal.status.value}]\n\n"
        f"<b>{deal.title}</b>\n<i>{deal.description}</i>\n\n"
        f"Сумма: <b>{deal.amount} {deal.currency}</b>\n"
        f"Комиссия ({settings.COMMISSION_PERCENT}%): {commission} {deal.currency}\n"
        f"Итого к оплате: <b>{total} {deal.currency}</b>\n\n"
        f"Продавец: <code>{deal.seller_id}</code>\n"
        f"Покупатель: <code>{buyer_str}</code>"
    )

    if deal.status == DealStatus.AWAITING_PAYMENT and viewer_id == deal.buyer_id:
        text += (
            f"\n\n<b>Реквизиты для оплаты:</b>\n"
            f"<code>{settings.GUARANTOR_WALLET}</code>\n"
            "После перевода ожидайте подтверждения."
        )

    return text, deal_actions_kb(deal, viewer_id, is_admin)


async def _notify(bot: Bot, user_id: int | None, text: str) -> None:
    if not user_id:
        return
    try:
        await bot.send_message(user_id, text)
    except Exception:
        pass


# ---- Create FSM ----
@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(DealCreate.title)
    await message.answer("Создание сделки.\n\nВведите <b>название</b> (что продаёте):")


@router.message(DealCreate.title)
async def fsm_title(message: Message, state: FSMContext) -> None:
    t = (message.text or "").strip()
    if not (2 <= len(t) <= 100):
        await message.answer("Название 2–100 символов.")
        return
    await state.update_data(title=t)
    await state.set_state(DealCreate.description)
    await message.answer("Введите <b>описание</b> сделки:")


@router.message(DealCreate.description)
async def fsm_desc(message: Message, state: FSMContext) -> None:
    d = (message.text or "").strip()
    if not (5 <= len(d) <= 1000):
        await message.answer("Описание 5–1000 символов.")
        return
    await state.update_data(description=d)
    await state.set_state(DealCreate.amount)
    await message.answer("Введите <b>сумму</b> (число):")


@router.message(DealCreate.amount)
async def fsm_amount(message: Message, state: FSMContext) -> None:
    try:
        a = float((message.text or "").replace(",", ".").strip())
        if a <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите положительное число.")
        return
    await state.update_data(amount=a)
    await state.set_state(DealCreate.currency)
    await message.answer("Валюта (USDT, RUB, USD…):")


@router.message(DealCreate.currency)
async def fsm_currency(message: Message, state: FSMContext) -> None:
    c = (message.text or "").strip().upper()
    if not (1 <= len(c) <= 10):
        await message.answer("1–10 символов.")
        return
    await state.update_data(currency=c)
    data = await state.get_data()
    commission = _commission(data["amount"])
    total = _total(data["amount"])
    preview = (
        "<b>Проверьте:</b>\n\n"
        f"Название: {data['title']}\nОписание: {data['description']}\n"
        f"Сумма: {data['amount']} {c}\nКомиссия: {commission} {c}\n"
        f"Итого покупателю: <b>{total} {c}</b>"
    )
    await state.set_state(DealCreate.confirm)
    await message.answer(preview, reply_markup=confirm_deal_kb())


@router.callback_query(DealCreate.confirm, F.data == "deal:cancel")
async def fsm_cancel(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await cb.message.edit_text("Создание отменено.")
    await cb.answer()


@router.callback_query(DealCreate.confirm, F.data == "deal:confirm")
async def fsm_confirm(cb: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    async with session_scope() as s:
        await upsert_user(s, cb.from_user)
        deal = await create_deal(
            s, seller_id=cb.from_user.id,
            title=data["title"], description=data["description"],
            amount=data["amount"], currency=data["currency"],
        )
        deal_id = deal.id
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=deal_{deal_id}"
    await cb.message.edit_text(
        f"Сделка <b>#{deal_id}</b> создана!\n\nСсылка для покупателя:\n{link}",
        reply_markup=share_deal_kb(deal_id, me.username),
    )
    await cb.answer("Создано")


# ---- View ----
@router.message(Command("deal"))
async def cmd_deal(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Использование: /deal &lt;id&gt;")
        return
    deal_id = int(parts[1].strip())
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal:
            await message.answer("Сделка не найдена.")
            return
        text, kb = await render_deal(s, deal, message.from_user.id, settings.is_admin(message.from_user.id))
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("deal:view:"))
async def cb_view(cb: CallbackQuery) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal:
            await cb.answer("Не найдена", show_alert=True)
            return
        text, kb = await render_deal(s, deal, cb.from_user.id, settings.is_admin(cb.from_user.id))
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


# ---- Join (inline button) ----
@router.callback_query(F.data.startswith("deal:join:"))
async def cb_join(cb: CallbackQuery, bot: Bot) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        await upsert_user(s, cb.from_user)
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.OPEN:
            await cb.answer("Сделка недоступна", show_alert=True)
            return
        if deal.seller_id == cb.from_user.id:
            await cb.answer("Нельзя купить свою сделку", show_alert=True)
            return
        deal.buyer_id = cb.from_user.id
        await set_status(s, deal, DealStatus.AWAITING_PAYMENT)
        seller_id = deal.seller_id
        amount = deal.amount
        currency = deal.currency

    total = _total(amount)
    # Notify seller
    await _notify(bot, seller_id,
                  f"\U0001f514 К вашей сделке #{deal_id} присоединился покупатель!\nОжидается оплата {total} {currency}.")
    # Notify admins
    for aid in settings.ADMIN_IDS:
        await _notify(bot, aid, f"[admin] Сделка #{deal_id}: покупатель присоединился.")

    await cb.message.answer(
        f"Вы присоединились к сделке #{deal_id}.\n\n"
        f"К оплате: <b>{total} {currency}</b>\n"
        f"Реквизиты: <code>{settings.GUARANTOR_WALLET}</code>\n\n"
        "После перевода ожидайте подтверждения гаранта."
    )
    await cb.answer("Присоединились")


# ---- Admin: confirm payment ----
@router.callback_query(F.data.startswith("deal:paid:"))
async def cb_paid(cb: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(cb.from_user.id):
        await cb.answer("Только админ", show_alert=True)
        return
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.AWAITING_PAYMENT:
            await cb.answer("Статус не подходит", show_alert=True)
            return
        await set_status(s, deal, DealStatus.PAID)
        seller_id, buyer_id = deal.seller_id, deal.buyer_id
    await _notify(bot, seller_id, f"\U0001f4b0 Оплата по сделке #{deal_id} подтверждена. Передайте товар.")
    await _notify(bot, buyer_id, f"\U0001f4b0 Оплата по сделке #{deal_id} получена. Ожидайте товар.")
    await cb.answer("Оплата подтверждена")


# ---- Seller: delivered ----
@router.callback_query(F.data.startswith("deal:delivered:"))
async def cb_delivered(cb: CallbackQuery, bot: Bot) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.seller_id != cb.from_user.id or deal.status != DealStatus.PAID:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.DELIVERED)
        buyer_id = deal.buyer_id
    await _notify(bot, buyer_id, f"\U0001f4e6 Продавец отправил товар по сделке #{deal_id}. Подтвердите получение.")
    await cb.answer("Покупатель уведомлён")


# ---- Buyer: complete ----
@router.callback_query(F.data.startswith("deal:complete:"))
async def cb_complete(cb: CallbackQuery, bot: Bot) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.buyer_id != cb.from_user.id or deal.status != DealStatus.DELIVERED:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.COMPLETED)
        seller_id, amount, currency = deal.seller_id, deal.amount, deal.currency
    await _notify(bot, seller_id, f"\u2705 Сделка #{deal_id} завершена! Выплата {amount} {currency}.")
    for aid in settings.ADMIN_IDS:
        await _notify(bot, aid, f"[admin] Сделка #{deal_id} завершена. Выплатите продавцу {amount} {currency}.")
    await cb.answer("Готово")


# ---- Cancel (seller, OPEN only) ----
@router.callback_query(F.data.startswith("deal:cancel:"))
async def cb_cancel_deal(cb: CallbackQuery) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.seller_id != cb.from_user.id or deal.status != DealStatus.OPEN:
            await cb.answer("Нельзя отменить", show_alert=True)
            return
        await set_status(s, deal, DealStatus.CANCELLED)
    await cb.message.answer(f"Сделка #{deal_id} отменена.")
    await cb.answer("Отменено")
