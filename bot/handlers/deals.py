"""Deal lifecycle handlers: create / join / pay / deliver / complete / cancel."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import (
    create_deal,
    get_deal,
    session_scope,
    set_status,
    upsert_user,
)
from ..keyboards import (
    confirm_deal_kb,
    deal_actions_kb,
    share_deal_kb,
)
from ..models import Deal, DealStatus
from ..states import DealCreate

router = Router(name="deals")
settings = get_settings()


def _commission(amount: float) -> float:
    return round(amount * settings.COMMISSION_PERCENT / 100, 2)


def _total_to_pay(amount: float) -> float:
    return round(amount + _commission(amount), 2)


async def render_deal(
    session: AsyncSession, deal: Deal, viewer_id: int, is_admin: bool
) -> tuple[str, InlineKeyboardMarkup]:
    seller = deal.seller_id
    buyer = deal.buyer_id or "—"
    commission = _commission(deal.amount)
    total = _total_to_pay(deal.amount)

    text = (
        f"<b>Сделка #{deal.id}</b>\n"
        f"<b>Статус:</b> {deal.status.value}\n\n"
        f"<b>{deal.title}</b>\n"
        f"<i>{deal.description}</i>\n\n"
        f"Сумма: <b>{deal.amount} {deal.currency}</b>\n"
        f"Комиссия ({settings.COMMISSION_PERCENT}%): {commission} {deal.currency}\n"
        f"К оплате покупателем: <b>{total} {deal.currency}</b>\n\n"
        f"Продавец: <code>{seller}</code>\n"
        f"Покупатель: <code>{buyer}</code>"
    )

    if deal.status == DealStatus.AWAITING_PAYMENT and viewer_id == deal.buyer_id:
        text += (
            "\n\n<b>Реквизиты для оплаты:</b>\n"
            f"<code>{settings.GUARANTOR_WALLET}</code>\n"
            "После перевода ожидайте подтверждения от гаранта."
        )

    return text, deal_actions_kb(deal, viewer_id, is_admin)


async def _notify(bot: Bot, user_id: int | None, text: str) -> None:
    if not user_id:
        return
    try:
        await bot.send_message(user_id, text)
    except Exception:
        pass


# ------------- Create -------------
@router.message(F.text == "Создать сделку")
@router.message(Command("new"))
async def new_deal(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(DealCreate.title)
    await message.answer(
        "Создание сделки.\n\nВведите <b>название</b> (кратко, что продаёте):"
    )


@router.message(DealCreate.title)
async def deal_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not (2 <= len(title) <= 100):
        await message.answer("Название должно быть от 2 до 100 символов. Повторите:")
        return
    await state.update_data(title=title)
    await state.set_state(DealCreate.description)
    await message.answer("Введите <b>описание</b> сделки (условия, что входит):")


@router.message(DealCreate.description)
async def deal_description(message: Message, state: FSMContext) -> None:
    desc = (message.text or "").strip()
    if not (5 <= len(desc) <= 1000):
        await message.answer("Описание должно быть 5–1000 символов. Повторите:")
        return
    await state.update_data(description=desc)
    await state.set_state(DealCreate.amount)
    await message.answer("Введите <b>сумму</b> сделки (число, например 100):")


@router.message(DealCreate.amount)
async def deal_amount(message: Message, state: FSMContext) -> None:
    try:
        amount = float((message.text or "").replace(",", ".").strip())
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Некорректная сумма. Введите положительное число:")
        return
    await state.update_data(amount=amount)
    await state.set_state(DealCreate.currency)
    await message.answer("Введите <b>валюту</b> (USDT, USD, RUB, ...):")


@router.message(DealCreate.currency)
async def deal_currency(message: Message, state: FSMContext) -> None:
    cur = (message.text or "").strip().upper()
    if not (1 <= len(cur) <= 10):
        await message.answer("Код валюты 1–10 символов. Повторите:")
        return
    await state.update_data(currency=cur)

    data = await state.get_data()
    commission = _commission(data["amount"])
    total = _total_to_pay(data["amount"])
    preview = (
        "<b>Проверьте данные сделки:</b>\n\n"
        f"Название: {data['title']}\n"
        f"Описание: {data['description']}\n"
        f"Сумма: {data['amount']} {cur}\n"
        f"Комиссия ({settings.COMMISSION_PERCENT}%): {commission} {cur}\n"
        f"К оплате покупателем: <b>{total} {cur}</b>"
    )
    await state.set_state(DealCreate.confirm)
    await message.answer(preview, reply_markup=confirm_deal_kb())


@router.callback_query(DealCreate.confirm, F.data == "deal:cancel")
async def deal_cancel_create(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await cb.message.edit_text("Создание сделки отменено.")
    await cb.answer()


@router.callback_query(DealCreate.confirm, F.data == "deal:confirm")
async def deal_confirm_create(cb: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()

    async with session_scope() as s:
        user = await upsert_user(s, cb.from_user)
        deal = await create_deal(
            s,
            seller_id=user.id,
            title=data["title"],
            description=data["description"],
            amount=data["amount"],
            currency=data["currency"],
        )
        deal_id = deal.id

    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=deal_{deal_id}"
    await cb.message.edit_text(
        f"Сделка <b>#{deal_id}</b> создана.\n\n"
        f"Поделитесь ссылкой с покупателем:\n{link}",
        reply_markup=share_deal_kb(deal_id, me.username),
    )
    await cb.answer("Создано")


# ------------- View -------------
@router.message(Command("deal"))
async def cmd_view_deal(message: Message) -> None:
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
        text, kb = await render_deal(
            s, deal, message.from_user.id, settings.is_admin(message.from_user.id)
        )
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("deal:view:"))
async def cb_view(cb: CallbackQuery) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal:
            await cb.answer("Сделка не найдена", show_alert=True)
            return
        text, kb = await render_deal(
            s, deal, cb.from_user.id, settings.is_admin(cb.from_user.id)
        )
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


# ------------- Join -------------
@router.callback_query(F.data.startswith("deal:join:"))
async def cb_join(cb: CallbackQuery, bot: Bot) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        await upsert_user(s, cb.from_user)
        deal = await get_deal(s, deal_id)
        if not deal:
            await cb.answer("Сделка не найдена", show_alert=True)
            return
        if deal.status != DealStatus.OPEN:
            await cb.answer("Сделка недоступна для присоединения", show_alert=True)
            return
        if deal.seller_id == cb.from_user.id:
            await cb.answer("Нельзя присоединиться к своей сделке", show_alert=True)
            return
        deal.buyer_id = cb.from_user.id
        await set_status(s, deal, DealStatus.AWAITING_PAYMENT)
        seller_id = deal.seller_id

    await _notify(
        bot,
        seller_id,
        f"К сделке <b>#{deal_id}</b> присоединился покупатель. Ожидается оплата.",
    )
    # notify admins
    for admin_id in settings.ADMIN_IDS:
        await _notify(
            bot,
            admin_id,
            f"[admin] Сделка #{deal_id}: покупатель присоединился, ожидается оплата.",
        )

    total = _total_to_pay(deal.amount) if deal else 0
    await cb.message.answer(
        f"Вы присоединились к сделке #{deal_id} как покупатель.\n\n"
        f"Переведите <b>{total} {deal.currency}</b> на реквизиты гаранта:\n"
        f"<code>{settings.GUARANTOR_WALLET}</code>\n\n"
        "После зачисления средств администратор подтвердит оплату."
    )
    await cb.answer("Вы присоединились")


# ------------- Admin marks paid -------------
@router.callback_query(F.data.startswith("deal:paid:"))
async def cb_paid(cb: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(cb.from_user.id):
        await cb.answer("Только для администратора", show_alert=True)
        return
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.status != DealStatus.AWAITING_PAYMENT:
            await cb.answer("Нельзя подтвердить оплату на этом статусе", show_alert=True)
            return
        await set_status(s, deal, DealStatus.PAID)
        seller_id, buyer_id = deal.seller_id, deal.buyer_id

    await _notify(bot, seller_id, f"Оплата по сделке #{deal_id} подтверждена гарантом. Можно передавать товар.")
    await _notify(bot, buyer_id, f"Ваша оплата по сделке #{deal_id} получена. Ожидайте передачу товара от продавца.")
    await cb.answer("Оплата подтверждена")


# ------------- Seller: delivered -------------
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

    await _notify(
        bot,
        buyer_id,
        f"Продавец отметил передачу по сделке #{deal_id}. "
        "Проверьте и подтвердите получение.",
    )
    await cb.answer("Покупатель уведомлён")


# ------------- Buyer: complete -------------
@router.callback_query(F.data.startswith("deal:complete:"))
async def cb_complete(cb: CallbackQuery, bot: Bot) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.buyer_id != cb.from_user.id or deal.status != DealStatus.DELIVERED:
            await cb.answer("Недоступно", show_alert=True)
            return
        await set_status(s, deal, DealStatus.COMPLETED)
        seller_id = deal.seller_id
        amount = deal.amount
        currency = deal.currency

    await _notify(
        bot,
        seller_id,
        f"Сделка #{deal_id} завершена. Средства ({amount} {currency}) будут отправлены вам гарантом.",
    )
    for admin_id in settings.ADMIN_IDS:
        await _notify(
            bot,
            admin_id,
            f"[admin] Сделка #{deal_id} завершена. Выплатите продавцу {amount} {currency}.",
        )
    await cb.answer("Готово")


# ------------- Cancel (by seller, only if OPEN) -------------
@router.callback_query(F.data.startswith("deal:cancel:"))
async def cb_cancel(cb: CallbackQuery) -> None:
    deal_id = int(cb.data.split(":")[2])
    async with session_scope() as s:
        deal = await get_deal(s, deal_id)
        if not deal or deal.seller_id != cb.from_user.id or deal.status != DealStatus.OPEN:
            await cb.answer("Нельзя отменить", show_alert=True)
            return
        await set_status(s, deal, DealStatus.CANCELLED)
    await cb.answer("Сделка отменена")
    await cb.message.answer(f"Сделка #{deal_id} отменена.")
