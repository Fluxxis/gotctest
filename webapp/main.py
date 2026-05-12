"""FastAPI backend for OTK Mini App."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select

from bot.config import get_settings
from bot.database import create_deal, init_db, session_scope, upsert_user
from bot.models import Deal, DealStatus

from .auth import InitDataError, validate_init_data

settings = get_settings()
app = FastAPI(title="OTK Guarantor Web App")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
async def _startup() -> None:
    await init_db()


class _TgUser:
    """Duck-typed user compatible with upsert_user()."""

    def __init__(self, data: dict):
        self.id = int(data["id"])
        self.username = data.get("username")
        self.full_name = " ".join(
            filter(None, [data.get("first_name"), data.get("last_name")])
        ) or None


async def _authenticate(init_data: str) -> _TgUser:
    try:
        info = validate_init_data(init_data, settings.BOT_TOKEN)
    except InitDataError as e:
        raise HTTPException(status_code=401, detail=f"invalid initData: {e}")
    if not info.get("user"):
        raise HTTPException(status_code=401, detail="user missing in initData")
    return _TgUser(info["user"])


# ---------- UI ----------
@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


# ---------- API ----------
class DealOut(BaseModel):
    id: int
    title: str
    description: str
    amount: float
    currency: str
    status: str
    role: str
    seller_id: int
    buyer_id: int | None

    @classmethod
    def from_model(cls, d: Deal, viewer_id: int) -> "DealOut":
        role = "seller" if d.seller_id == viewer_id else (
            "buyer" if d.buyer_id == viewer_id else "other"
        )
        return cls(
            id=d.id,
            title=d.title,
            description=d.description,
            amount=d.amount,
            currency=d.currency,
            status=d.status.value,
            role=role,
            seller_id=d.seller_id,
            buyer_id=d.buyer_id,
        )


class CreateDealIn(BaseModel):
    title: str
    description: str
    amount: float
    currency: str = "USDT"


@app.get("/api/me")
async def api_me(x_init_data: str = Header(alias="X-Init-Data")) -> dict:
    user = await _authenticate(x_init_data)
    async with session_scope() as s:
        u = await upsert_user(s, user)
    return {
        "id": u.id,
        "username": u.username,
        "full_name": u.full_name,
        "is_admin": settings.is_admin(u.id),
        "commission_percent": settings.COMMISSION_PERCENT,
        "guarantor_wallet": settings.GUARANTOR_WALLET,
    }


@app.get("/api/deals")
async def api_deals(x_init_data: str = Header(alias="X-Init-Data")) -> list[DealOut]:
    user = await _authenticate(x_init_data)
    async with session_scope() as s:
        q = await s.execute(
            select(Deal)
            .where((Deal.seller_id == user.id) | (Deal.buyer_id == user.id))
            .order_by(Deal.created_at.desc())
            .limit(50)
        )
        deals = q.scalars().all()
    return [DealOut.from_model(d, user.id) for d in deals]


@app.post("/api/deals")
async def api_create_deal(
    payload: CreateDealIn,
    x_init_data: str = Header(alias="X-Init-Data"),
) -> DealOut:
    user = await _authenticate(x_init_data)

    title = payload.title.strip()
    desc = payload.description.strip()
    if not (2 <= len(title) <= 100):
        raise HTTPException(400, "title length 2..100")
    if not (5 <= len(desc) <= 1000):
        raise HTTPException(400, "description length 5..1000")
    if payload.amount <= 0:
        raise HTTPException(400, "amount must be positive")

    async with session_scope() as s:
        u = await upsert_user(s, user)
        deal = await create_deal(
            s,
            seller_id=u.id,
            title=title,
            description=desc,
            amount=payload.amount,
            currency=payload.currency.strip().upper() or "USDT",
        )
        return DealOut.from_model(deal, user.id)


@app.get("/api/deals/{deal_id}")
async def api_get_deal(
    deal_id: int,
    x_init_data: str = Header(alias="X-Init-Data"),
) -> DealOut:
    user = await _authenticate(x_init_data)
    async with session_scope() as s:
        deal = await s.get(Deal, deal_id)
        if not deal:
            raise HTTPException(404, "deal not found")
        if user.id not in (deal.seller_id, deal.buyer_id) and not settings.is_admin(user.id):
            raise HTTPException(403, "forbidden")
        return DealOut.from_model(deal, user.id)


@app.get("/healthz")
async def health() -> dict:
    return {"ok": True}
