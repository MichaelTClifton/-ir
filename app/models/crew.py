from datetime import date, datetime
from enum import Enum
from sqlalchemy import String, Float, Date, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base


class CrewRole(str, Enum):
    PIC = "PIC"           # Pilot in Command
    SIC = "SIC"           # Second in Command
    FE = "FE"             # Flight Engineer
    CABIN = "CABIN"       # Cabin crew
    DISPATCH = "DISPATCH" # Dispatcher (ground)


class LicenseType(str, Enum):
    ATP = "ATP"
    CPL = "CPL"
    PPL = "PPL"
    CABIN = "CABIN_CERT"


class CrewMember(Base):
    __tablename__ = "crew_members"

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    employee_id: Mapped[str | None] = mapped_column(String(32), unique=True)

    # License
    license_type: Mapped[LicenseType] = mapped_column(SAEnum(LicenseType))
    license_number: Mapped[str | None] = mapped_column(String(32))
    license_country: Mapped[str | None] = mapped_column(String(2))  # ISO-3166
    license_expiry: Mapped[date | None] = mapped_column(Date)

    # Medical
    medical_class: Mapped[str | None] = mapped_column(String(4))   # Class 1, 2, 3
    medical_expiry: Mapped[date | None] = mapped_column(Date)

    # Passport (for APIS / international ops)
    passport_number: Mapped[str | None] = mapped_column(String(20))
    passport_country: Mapped[str | None] = mapped_column(String(2))
    passport_expiry: Mapped[date | None] = mapped_column(Date)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    nationality: Mapped[str | None] = mapped_column(String(2))

    # Type ratings (stored as comma-separated ICAO type codes for simplicity)
    type_ratings: Mapped[str | None] = mapped_column(String(256))

    assignments: Mapped[list["FlightCrewAssignment"]] = relationship(back_populates="crew_member")


class FlightCrewAssignment(Base):
    __tablename__ = "flight_crew_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    crew_member_id: Mapped[int] = mapped_column(ForeignKey("crew_members.id"))
    role: Mapped[CrewRole] = mapped_column(SAEnum(CrewRole))

    # Duty time tracking per assignment
    report_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    release_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    flight_time_hours: Mapped[float | None] = mapped_column(Float)

    crew_member: Mapped["CrewMember"] = relationship(back_populates="assignments")
    flight: Mapped["Flight"] = relationship(back_populates="crew_assignments")  # noqa: F821


class DutyTimeRecord(Base):
    """Accumulated duty/rest tracking for FAA Part 117 and EASA ORO.FTL compliance."""
    __tablename__ = "duty_time_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    crew_member_id: Mapped[int] = mapped_column(ForeignKey("crew_members.id"))

    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Hours in period
    flight_duty_period_hours: Mapped[float | None] = mapped_column(Float)
    actual_flight_time_hours: Mapped[float | None] = mapped_column(Float)
    rest_period_hours: Mapped[float | None] = mapped_column(Float)

    # Rolling accumulators (populated by duty_time service)
    cumulative_7_day_hours: Mapped[float | None] = mapped_column(Float)
    cumulative_28_day_hours: Mapped[float | None] = mapped_column(Float)
    cumulative_365_day_hours: Mapped[float | None] = mapped_column(Float)

    regulatory_framework: Mapped[str] = mapped_column(String(16), default="FAA_117")
