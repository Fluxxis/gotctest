"""Inline & reply keyboards for the OTK bot."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from .config import get_settings
from .models import Deal, DealStatus

settings = get_settings()


def main_menu() -> ReplyKeyboardMarkup:
    kb = [
        [
            KeyboardButton(text="Создать сделку"),
            KeyboardButton(text="Мои сделки"),
        ],
        [
            KeyboardButton(
                text="Открыть панель (Web App)",
                web_app=WebAppInfo(url=settings.WEBAPP_URL),
            )
        ],
        [KeyboardButton(text="Помощь")],
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


def confirm_deal_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Подтвердить", callback_data="deal:confirm"),
                InlineKeyboardButton(text="Отмена", callback_data="deal:cancel"),
            ]
        ]
    )


def share_deal_kb(deal_id: int, bot_username: str) -> InlineKeyboardMarkup:
    link = f"https://t.me/{bot_username}?start=deal_{deal_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Поделиться сделкой", url=f"tg://msg_url?url={link}")],
            [InlineKeyboardButton(text="Открыть сделку", callback_data=f"deal:view:{deal_id}")],
        ]
    )


def deal_actions_kb(deal: Deal, viewer_id: int, is_admin: bool) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    d_id = deal.id
    is_seller = viewer_id == deal.seller_id
    is_buyer = viewer_id == deal.buyer_id

    if deal.status == DealStatus.OPEN and not is_seller:
        rows.append([InlineKeyboardButton(text="Присоединиться как покупатель",
                                          callback_data=f"deal:join:{d_id}")])

    if deal.status == DealStatus.AWAITING_PAYMENT and is_admin:
        rows.append([InlineKeyboardButton(text="Подтвердить оплату (admin)",
                                          callback_data=f"deal:paid:{d_id}")])

    if deal.status == DealStatus.PAID and is_seller:
        rows.append([InlineKeyboardButton(text="Товар отправлен",
                                          callback_data=f"deal:delivered:{d_id}")])

    if deal.status == DealStatus.DELIVERED and is_buyer:
        rows.append([InlineKeyboardButton(text="Подтвердить получение",
                                          callback_data=f"deal:complete:{d_id}")])

    if deal.status in (DealStatus.PAID, DealStatus.DELIVERED) and (is_buyer or is_seller):
        rows.append([InlineKeyboardButton(text="Открыть спор",
                                          callback_data=f"deal:dispute:{d_id}")])

    if deal.status == DealStatus.DISPUTED and is_admin:
        rows.append([
            InlineKeyboardButton(text="Вернуть покупателю",
                                 callback_data=f"dispute:refund:{d_id}"),
            InlineKeyboardButton(text="Отдать продавцу",
                                 callback_data=f"dispute:release:{d_id}"),
        ])

    if deal.status == DealStatus.OPEN and is_seller:
        rows.append([InlineKeyboardButton(text="Отменить сделку",
                                          callback_data=f"deal:cancel:{d_id}")])

    return InlineKeyboardMarkup(inline_keyboard=rows)
