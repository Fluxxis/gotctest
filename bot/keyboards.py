"""Keyboards for Trustify Market bot."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)

from .config import get_settings
from .models import Deal, DealStatus

settings = get_settings()


def start_kb() -> InlineKeyboardMarkup:
    """Welcome message inline keyboard with Web App button."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="\U0001f6e1 Открыть Trustify Market",
            web_app=WebAppInfo(url=settings.WEBAPP_URL),
        )],
        [InlineKeyboardButton(text="\U0001f4cb Мои сделки", callback_data="my_deals")],
        [InlineKeyboardButton(text="\u2753 Помощь", callback_data="help")],
    ])


def confirm_deal_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="\u2705 Подтвердить", callback_data="deal:confirm"),
            InlineKeyboardButton(text="\u274c Отмена", callback_data="deal:cancel"),
        ]
    ])


def share_deal_kb(deal_id: int, bot_username: str) -> InlineKeyboardMarkup:
    link = f"https://t.me/{bot_username}?start=deal_{deal_id}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="\U0001f517 Ссылка для покупателя", url=link)],
        [InlineKeyboardButton(text="\U0001f4c4 Открыть сделку", callback_data=f"deal:view:{deal_id}")],
    ])


def deal_actions_kb(deal: Deal, viewer_id: int, is_admin: bool) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    d_id = deal.id
    is_seller = viewer_id == deal.seller_id
    is_buyer = viewer_id == deal.buyer_id

    if deal.status == DealStatus.OPEN and not is_seller:
        rows.append([InlineKeyboardButton(text="\U0001f91d Присоединиться (покупатель)", callback_data=f"deal:join:{d_id}")])

    if deal.status == DealStatus.AWAITING_PAYMENT and is_admin:
        rows.append([InlineKeyboardButton(text="\U0001f4b0 Подтвердить оплату", callback_data=f"deal:paid:{d_id}")])

    if deal.status == DealStatus.PAID and is_seller:
        rows.append([InlineKeyboardButton(text="\U0001f4e6 Товар отправлен", callback_data=f"deal:delivered:{d_id}")])

    if deal.status == DealStatus.DELIVERED and is_buyer:
        rows.append([InlineKeyboardButton(text="\u2705 Подтвердить получение", callback_data=f"deal:complete:{d_id}")])

    if deal.status in (DealStatus.PAID, DealStatus.DELIVERED) and (is_buyer or is_seller):
        rows.append([InlineKeyboardButton(text="\u26a0\ufe0f Открыть спор", callback_data=f"deal:dispute:{d_id}")])

    if deal.status == DealStatus.DISPUTED and is_admin:
        rows.append([
            InlineKeyboardButton(text="↩ Возврат покупателю", callback_data=f"dispute:refund:{d_id}"),
            InlineKeyboardButton(text="→ Продавцу", callback_data=f"dispute:release:{d_id}"),
        ])

    if deal.status == DealStatus.OPEN and is_seller:
        rows.append([InlineKeyboardButton(text="\u274c Отменить", callback_data=f"deal:cancel:{d_id}")])

    return InlineKeyboardMarkup(inline_keyboard=rows)
