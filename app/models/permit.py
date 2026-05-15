from datetime import date, datetime
from enum import Enum
from sqlalchemy import String, Date, DateTime, Text, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base


class PermitType(str, Enum):
    OVERFLIGHT = "OVERFLIGHT"    # Airspace overflight clearance
    LANDING = "LANDING"          # Landing / traffic rights
    DIPLOMATIC = "DIPLOMATIC"    # Diplomatic clearance for state/ferry ops
    CUSTOMS = "CUSTOMS"          # Customs pre-clearance
    NOISE = "NOISE"              # Noise curfew waiver


class PermitStatus(str, Enum):
    REQUIRED = "REQUIRED"
    APPLIED = "APPLIED"
    APPROVED = "APPROVED"
    DENIED = "DENIED"
    EXPIRED = "EXPIRED"
    WAIVED = "WAIVED"


class OverflightPermit(Base):
    __tablename__ = "overflight_permits"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))

    permit_type: Mapped[PermitType] = mapped_column(SAEnum(PermitType))
    status: Mapped[PermitStatus] = mapped_column(SAEnum(PermitStatus), default=PermitStatus.REQUIRED)

    # Jurisdiction
    country_code: Mapped[str] = mapped_column(String(2))   # ISO-3166
    authority_name: Mapped[str | None] = mapped_column(String(128))

    # Validity
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)

    # Reference numbers
    permit_reference: Mapped[str | None] = mapped_column(String(64))
    application_reference: Mapped[str | None] = mapped_column(String(64))

    # Trip support provider handling this permit (e.g. Universal Weather)
    handled_by: Mapped[str | None] = mapped_column(String(128))

    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    notes: Mapped[str | None] = mapped_column(Text)

    flight: Mapped["Flight"] = relationship(back_populates="permits")  # noqa: F821
