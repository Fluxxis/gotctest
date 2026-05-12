"""Admin-only commands."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import func, select

from ..config import get_settings
from ..database import session_scope
from ..models import Deal, DealStatus

router = Router(name="admin")
settings = get_settings()


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if not settings.is_admin(message.from_user.id):
        return

    async with session_scope() as s:
        q = await s.execute(
            select(Deal.status, func.count(Deal.id)).group_by(Deal.status)
        )
        rows = q.all()
        total_q = await s.execute(select(func.count(Deal.id)))
        total = total_q.scalar_one()

    if not rows:
        await message.answer("Сделок пока нет.")
        return

    lines = [f"<b>Всего сделок:</b> {total}", ""]
    for status, count in rows:
        lines.append(f"{status.value}: {count}")
    await message.answer("\n".join(lines))


@router.message(Command("pending"))
async def cmd_pending(message: Message) -> None:
    if not settings.is_admin(message.from_user.id):
        return

    async with session_scope() as s:
        q = await s.execute(
            select(Deal)
            .where(Deal.status.in_([DealStatus.AWAITING_PAYMENT, DealStatus.DISPUTED]))
            .order_by(Deal.created_at.desc())
            .limit(30)
        )
        deals = q.scalars().all()

    if not deals:
        await message.answer("Нет сделок, требующих внимания.")
        return

    lines = ["<b>Требуют внимания:</b>"]
    for d in deals:
        lines.append(f"#{d.id} · {d.status.value} · {d.amount} {d.currency} · /deal {d.id}")
    await message.answer("\n".join(lines))
