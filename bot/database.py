"""Async SQLAlchemy engine / session + CRUD helpers."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .config import get_settings
from .models import Base, Deal, DealStatus, Dispute, Requisite, RequisiteType, User

settings = get_settings()

engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True)
SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine, expire_on_commit=False, class_=AsyncSession
)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ---- user ----
async def upsert_user(session: AsyncSession, tg_user) -> User:
    user = await session.get(User, tg_user.id)
    if user is None:
        user = User(id=tg_user.id, username=tg_user.username, full_name=tg_user.full_name)
        session.add(user)
    else:
        user.username = tg_user.username
        user.full_name = tg_user.full_name
    await session.flush()
    return user


# ---- deal ----
async def create_deal(
    session: AsyncSession, *, seller_id: int, title: str,
    description: str, amount: float, currency: str = "USDT",
) -> Deal:
    deal = Deal(
        seller_id=seller_id, title=title, description=description,
        amount=amount, currency=currency, status=DealStatus.OPEN,
    )
    session.add(deal)
    await session.flush()
    return deal


async def get_deal(session: AsyncSession, deal_id: int) -> Deal | None:
    return await session.get(Deal, deal_id)


async def set_status(session: AsyncSession, deal: Deal, status: DealStatus) -> None:
    deal.status = status
    await session.flush()


async def open_dispute(session: AsyncSession, deal: Deal, opened_by: int, reason: str) -> Dispute:
    dispute = Dispute(deal_id=deal.id, opened_by=opened_by, reason=reason)
    deal.status = DealStatus.DISPUTED
    session.add(dispute)
    await session.flush()
    return dispute


# ---- requisites ----
async def add_requisite(
    session: AsyncSession, *, user_id: int,
    req_type: RequisiteType, label: str, value: str,
) -> Requisite:
    req = Requisite(user_id=user_id, type=req_type, label=label, value=value)
    session.add(req)
    await session.flush()
    return req


async def get_user_requisites(session: AsyncSession, user_id: int) -> List[Requisite]:
    q = await session.execute(
        select(Requisite).where(Requisite.user_id == user_id).order_by(Requisite.created_at.desc())
    )
    return list(q.scalars().all())


async def delete_requisite(session: AsyncSession, req_id: int, user_id: int) -> bool:
    req = await session.get(Requisite, req_id)
    if req and req.user_id == user_id:
        await session.delete(req)
        await session.flush()
        return True
    return False
