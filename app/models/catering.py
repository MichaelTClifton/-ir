from datetime import datetime
from enum import Enum
from sqlalchemy import String, Float, Integer, Text, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base


class CateringOrderStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    CONFIRMED = "CONFIRMED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class CateringOrder(Base):
    __tablename__ = "catering_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    status: Mapped[CateringOrderStatus] = mapped_column(
        SAEnum(CateringOrderStatus), default=CateringOrderStatus.DRAFT
    )

    # Provider info (most aviation caterers have no public API; this tracks manual orders)
    provider_name: Mapped[str | None] = mapped_column(String(128))
    provider_contact: Mapped[str | None] = mapped_column(String(256))
    service_airport_icao: Mapped[str] = mapped_column(String(4))

    # Timing
    required_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Cost
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float)
    actual_cost_usd: Mapped[float | None] = mapped_column(Float)

    special_instructions: Mapped[str | None] = mapped_column(Text)

    flight: Mapped["Flight"] = relationship(back_populates="catering_orders")  # noqa: F821
    items: Mapped[list["CateringOrderItem"]] = relationship(back_populates="order")


class CateringOrderItem(Base):
    __tablename__ = "catering_order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("catering_orders.id"))

    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str | None] = mapped_column(String(32))   # hot_meal, snack, beverage, etc.
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_cost_usd: Mapped[float | None] = mapped_column(Float)
    dietary_tags: Mapped[str | None] = mapped_column(String(128))  # vegan, kosher, gluten-free…
    notes: Mapped[str | None] = mapped_column(String(256))

    order: Mapped["CateringOrder"] = relationship(back_populates="items")
