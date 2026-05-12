"""SQLAlchemy models for OTK (garant) bot."""
from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class DealStatus(str, enum.Enum):
    OPEN = "open"                   # created by seller, waiting for buyer
    AWAITING_PAYMENT = "paying"     # buyer joined, must transfer funds to guarantor
    PAID = "paid"                   # admin confirmed incoming payment
    DELIVERED = "delivered"         # seller marked goods/service delivered
    COMPLETED = "completed"         # buyer confirmed -> funds released to seller
    DISPUTED = "disputed"           # buyer/seller opened a dispute
    CANCELLED = "cancelled"         # cancelled by parties or admin


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # tg id
    username: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    deals_as_seller: Mapped[list["Deal"]] = relationship(
        back_populates="seller", foreign_keys="Deal.seller_id"
    )
    deals_as_buyer: Mapped[list["Deal"]] = relationship(
        back_populates="buyer", foreign_keys="Deal.buyer_id"
    )


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(16), default="USDT")

    seller_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    buyer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))

    status: Mapped[DealStatus] = mapped_column(
        Enum(DealStatus), default=DealStatus.OPEN
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    seller: Mapped[User] = relationship(
        back_populates="deals_as_seller", foreign_keys=[seller_id]
    )
    buyer: Mapped[User | None] = relationship(
        back_populates="deals_as_buyer", foreign_keys=[buyer_id]
    )
    disputes: Mapped[list["Dispute"]] = relationship(
        back_populates="deal", cascade="all, delete-orphan"
    )


class Dispute(Base):
    __tablename__ = "disputes"

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deals.id"))
    opened_by: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)

    deal: Mapped[Deal] = relationship(back_populates="disputes")
