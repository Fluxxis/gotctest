"""SQLAlchemy models for Trustify Market."""
from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class DealStatus(str, enum.Enum):
    OPEN = "open"
    AWAITING_PAYMENT = "paying"
    PAID = "paid"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


class RequisiteType(str, enum.Enum):
    CRYPTO = "crypto"
    PHONE = "phone"
    CARD = "card"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    deals_as_seller = relationship("Deal", back_populates="seller", foreign_keys="Deal.seller_id")
    deals_as_buyer = relationship("Deal", back_populates="buyer", foreign_keys="Deal.buyer_id")
    requisites = relationship("Requisite", back_populates="user", cascade="all, delete-orphan")


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(16), default="USDT")

    seller_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    buyer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=True)

    status: Mapped[DealStatus] = mapped_column(Enum(DealStatus), default=DealStatus.OPEN)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    seller = relationship("User", back_populates="deals_as_seller", foreign_keys=[seller_id])
    buyer = relationship("User", back_populates="deals_as_buyer", foreign_keys=[buyer_id])
    disputes = relationship("Dispute", back_populates="deal", cascade="all, delete-orphan")


class Dispute(Base):
    __tablename__ = "disputes"

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deals.id"))
    opened_by: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    deal = relationship("Deal", back_populates="disputes")


class Requisite(Base):
    __tablename__ = "requisites"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    type: Mapped[RequisiteType] = mapped_column(Enum(RequisiteType))
    label: Mapped[str] = mapped_column(String(100))  # e.g. "BTC", "Sberbank", etc.
    value: Mapped[str] = mapped_column(String(255))   # address / phone / card number
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="requisites")
