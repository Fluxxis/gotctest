"""FastAPI backend for Trustify Market Mini App."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select

# Allow imports from parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.config import get_settings
from bot.database import (
    add_requisite,
    create_deal,
    delete_requisite,
    get_user_requisites,
    init_db,
    session_scope,
    upsert_user,
)
from bot.models import Deal, DealStatus, RequisiteType

from .auth import InitDataError, validate_init_data

settings = get_settings()
app = FastAPI(title="Trustify Market Web App")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
async def _startup() -> None:
    await init_db()


class _TgUser:
    def __init__(self, data: dict):
        self.id = int(data["id"])
        self.username = data.get("username")
        self.full_name = " ".join(filter(None, [data.get("first_name"), data.get("last_name")])) or None


async def _auth(init_data: str) -> _TgUser:
    try:
        info = validate_init_data(init_data, settings.BOT_TOKEN)
    except InitDataError as e:
        raise HTTPException(401, str(e))
    if not info.get("user"):
        raise HTTPException(401, "no user")
    return _TgUser(info["user"])


# ---------- Pages ----------
@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse((STATIC_DIR / "index.html").read_text("utf-8"))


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
    buyer_id: Optional[int] = None

    @classmethod
    def from_model(cls, d: Deal, uid: int) -> "DealOut":
        role = "seller" if d.seller_id == uid else ("buyer" if d.buyer_id == uid else "other")
        return cls(id=d.id, title=d.title, description=d.description,
                   amount=d.amount, currency=d.currency, status=d.status.value,
                   role=role, seller_id=d.seller_id, buyer_id=d.buyer_id)


class CreateDealIn(BaseModel):
    title: str
    description: str
    amount: float
    currency: str = "USDT"


class RequisiteOut(BaseModel):
    id: int
    type: str
    label: str
    value: str

    @classmethod
    def from_model(cls, r) -> "RequisiteOut":
        return cls(id=r.id, type=r.type.value, label=r.label, value=r.value)


class CreateRequisiteIn(BaseModel):
    type: str  # crypto / phone / card
    label: str
    value: str


@app.get("/api/me")
async def api_me(x_init_data: str = Header(alias="X-Init-Data")):
    user = await _auth(x_init_data)
    async with session_scope() as s:
        u = await upsert_user(s, user)
    return {
        "id": u.id, "username": u.username, "full_name": u.full_name,
        "is_admin": settings.is_admin(u.id),
        "commission_percent": settings.COMMISSION_PERCENT,
        "guarantor_wallet": settings.GUARANTOR_WALLET,
    }


@app.get("/api/deals")
async def api_deals(x_init_data: str = Header(alias="X-Init-Data")) -> List[DealOut]:
    user = await _auth(x_init_data)
    async with session_scope() as s:
        q = await s.execute(
            select(Deal).where((Deal.seller_id == user.id) | (Deal.buyer_id == user.id))
            .order_by(Deal.created_at.desc()).limit(50)
        )
        return [DealOut.from_model(d, user.id) for d in q.scalars().all()]


@app.post("/api/deals")
async def api_create_deal(payload: CreateDealIn, x_init_data: str = Header(alias="X-Init-Data")) -> DealOut:
    user = await _auth(x_init_data)
    title = payload.title.strip()
    desc = payload.description.strip()
    if not (2 <= len(title) <= 100):
        raise HTTPException(400, "title 2-100")
    if not (5 <= len(desc) <= 1000):
        raise HTTPException(400, "desc 5-1000")
    if payload.amount <= 0:
        raise HTTPException(400, "amount > 0")
    async with session_scope() as s:
        await upsert_user(s, user)
        deal = await create_deal(s, seller_id=user.id, title=title,
                                 description=desc, amount=payload.amount,
                                 currency=payload.currency.strip().upper() or "USDT")
        return DealOut.from_model(deal, user.id)


# --- Requisites ---
@app.get("/api/requisites")
async def api_get_requisites(x_init_data: str = Header(alias="X-Init-Data")) -> List[RequisiteOut]:
    user = await _auth(x_init_data)
    async with session_scope() as s:
        reqs = await get_user_requisites(s, user.id)
        return [RequisiteOut.from_model(r) for r in reqs]


@app.post("/api/requisites")
async def api_add_requisite(payload: CreateRequisiteIn, x_init_data: str = Header(alias="X-Init-Data")) -> RequisiteOut:
    user = await _auth(x_init_data)
    rtype = payload.type.strip().lower()
    if rtype not in ("crypto", "phone", "card"):
        raise HTTPException(400, "type must be crypto/phone/card")
    label = payload.label.strip()
    value = payload.value.strip()
    if not (1 <= len(label) <= 100):
        raise HTTPException(400, "label 1-100")
    if not (3 <= len(value) <= 255):
        raise HTTPException(400, "value 3-255")
    async with session_scope() as s:
        await upsert_user(s, user)
        req = await add_requisite(s, user_id=user.id, req_type=RequisiteType(rtype), label=label, value=value)
        return RequisiteOut.from_model(req)


@app.delete("/api/requisites/{req_id}")
async def api_del_requisite(req_id: int, x_init_data: str = Header(alias="X-Init-Data")):
    user = await _auth(x_init_data)
    async with session_scope() as s:
        ok = await delete_requisite(s, req_id, user.id)
    if not ok:
        raise HTTPException(404, "not found or not yours")
    return {"ok": True}


@app.get("/healthz")
async def health():
    return {"ok": True}
