from datetime import datetime
from enum import Enum
from sqlalchemy import String, Float, Integer, Boolean, DateTime, Text, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base


class FlightType(str, Enum):
    FERRY = "FERRY"       # Positioning flight, no revenue passengers
    CHARTER = "CHARTER"   # Revenue charter with passengers
    TRAINING = "TRAINING"


class FlightStatus(str, Enum):
    DRAFT = "DRAFT"
    PLANNED = "PLANNED"          # Route and crew assigned
    PERMITS_PENDING = "PERMITS_PENDING"
    DISPATCH_READY = "DISPATCH_READY"  # All pre-flight checks complete
    AIRBORNE = "AIRBORNE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ManifestStatus(str, Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class Flight(Base):
    __tablename__ = "flights"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_number: Mapped[str | None] = mapped_column(String(16), index=True)
    flight_type: Mapped[FlightType] = mapped_column(SAEnum(FlightType))
    status: Mapped[FlightStatus] = mapped_column(SAEnum(FlightStatus), default=FlightStatus.DRAFT)

    aircraft_id: Mapped[int] = mapped_column(ForeignKey("aircraft.id"))
    aircraft: Mapped["Aircraft"] = relationship(back_populates="flights")  # noqa: F821

    # Departure
    departure_icao: Mapped[str] = mapped_column(String(4))
    departure_iata: Mapped[str | None] = mapped_column(String(3))
    scheduled_departure: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actual_departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Arrival
    arrival_icao: Mapped[str] = mapped_column(String(4))
    arrival_iata: Mapped[str | None] = mapped_column(String(3))
    scheduled_arrival: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actual_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Route
    route_string: Mapped[str | None] = mapped_column(Text)   # ICAO route format
    requested_altitude: Mapped[int | None] = mapped_column(Integer)   # FL
    alternate_icao: Mapped[str | None] = mapped_column(String(4))
    alternate2_icao: Mapped[str | None] = mapped_column(String(4))
    distance_nm: Mapped[float | None] = mapped_column(Float)

    # Fuel
    fuel_onboard_lbs: Mapped[float | None] = mapped_column(Float)
    fuel_burn_estimated_lbs: Mapped[float | None] = mapped_column(Float)
    fuel_reserve_lbs: Mapped[float | None] = mapped_column(Float)

    # Regulatory filing
    icao_flight_plan_id: Mapped[str | None] = mapped_column(String(64))   # Eurocontrol IFPS ID
    faa_flight_plan_id: Mapped[str | None] = mapped_column(String(64))

    # Relationships
    crew_assignments: Mapped[list["FlightCrewAssignment"]] = relationship(back_populates="flight")  # noqa: F821
    passengers: Mapped[list["Passenger"]] = relationship(back_populates="flight")
    catering_orders: Mapped[list["CateringOrder"]] = relationship(back_populates="flight")  # noqa: F821
    permits: Mapped[list["OverflightPermit"]] = relationship(back_populates="flight")  # noqa: F821
    manifest: Mapped["FlightManifest | None"] = relationship(back_populates="flight", uselist=False)


class Passenger(Base):
    __tablename__ = "passengers"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))

    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    date_of_birth: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nationality: Mapped[str | None] = mapped_column(String(2))
    passport_number: Mapped[str | None] = mapped_column(String(20))
    passport_country: Mapped[str | None] = mapped_column(String(2))
    passport_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Seat / weight (for W&B)
    seat_number: Mapped[str | None] = mapped_column(String(4))
    weight_lbs: Mapped[float | None] = mapped_column(Float)

    # Catering preferences
    meal_preference: Mapped[str | None] = mapped_column(String(32))
    dietary_restrictions: Mapped[str | None] = mapped_column(String(256))

    flight: Mapped["Flight"] = relationship(back_populates="passengers")


class FlightManifest(Base):
    """APIS/PAXLST manifest tracking — one per flight."""
    __tablename__ = "flight_manifests"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"), unique=True)

    # eAPIS fields
    eapis_status: Mapped[ManifestStatus] = mapped_column(
        SAEnum(ManifestStatus), default=ManifestStatus.PENDING
    )
    eapis_submission_id: Mapped[str | None] = mapped_column(String(64))
    eapis_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eapis_xml: Mapped[str | None] = mapped_column(Text)   # stored for audit

    # EU EES / Schengen (future)
    schengen_filed: Mapped[bool] = mapped_column(Boolean, default=False)

    flight: Mapped["Flight"] = relationship(back_populates="manifest")
