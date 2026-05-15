from datetime import date
from sqlalchemy import String, Float, Integer, Date, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base


class Aircraft(Base):
    __tablename__ = "aircraft"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    icao24: Mapped[str | None] = mapped_column(String(6))  # hex ADS-B address
    type_code: Mapped[str] = mapped_column(String(8))       # ICAO type designator e.g. B738
    manufacturer: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    serial_number: Mapped[str | None] = mapped_column(String(32))
    year_manufactured: Mapped[int | None] = mapped_column(Integer)

    # Weight & Balance envelope (lbs)
    max_takeoff_weight_lbs: Mapped[float | None] = mapped_column(Float)
    max_landing_weight_lbs: Mapped[float | None] = mapped_column(Float)
    max_zero_fuel_weight_lbs: Mapped[float | None] = mapped_column(Float)
    operating_empty_weight_lbs: Mapped[float | None] = mapped_column(Float)

    # Fuel
    fuel_capacity_lbs: Mapped[float | None] = mapped_column(Float)
    fuel_type: Mapped[str | None] = mapped_column(String(8))  # JetA, AvGas, SAF

    # Performance (cruise)
    cruise_speed_ktas: Mapped[int | None] = mapped_column(Integer)
    cruise_altitude_ft: Mapped[int | None] = mapped_column(Integer)
    range_nm: Mapped[int | None] = mapped_column(Integer)

    # Regulatory
    registration_country: Mapped[str | None] = mapped_column(String(2))  # ISO-3166
    airworthiness_certificate: Mapped[str | None] = mapped_column(String(32))
    airworthiness_expiry: Mapped[date | None] = mapped_column(Date)

    flights: Mapped[list["Flight"]] = relationship(back_populates="aircraft")  # noqa: F821
