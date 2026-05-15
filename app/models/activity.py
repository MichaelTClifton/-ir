from sqlalchemy import String, Float, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base


class LayoverLocation(Base):
    """Airport/city where crew has a layover — drives activity recommendations."""
    __tablename__ = "layover_locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    airport_icao: Mapped[str] = mapped_column(String(4), index=True)
    city_name: Mapped[str | None] = mapped_column(String(128))
    country_code: Mapped[str | None] = mapped_column(String(2))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)

    activities: Mapped[list["ActivityRecommendation"]] = relationship(back_populates="location")


class ActivityRecommendation(Base):
    """Curated or API-sourced activity for crew at a layover location."""
    __tablename__ = "activity_recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("layover_locations.id"))

    name: Mapped[str] = mapped_column(String(256))
    category: Mapped[str | None] = mapped_column(String(64))   # restaurant, museum, tour, etc.
    description: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(String(512))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    distance_from_airport_km: Mapped[float | None] = mapped_column(Float)

    # External IDs for deep-linking
    foursquare_id: Mapped[str | None] = mapped_column(String(64))
    google_place_id: Mapped[str | None] = mapped_column(String(256))

    rating: Mapped[float | None] = mapped_column(Float)
    price_level: Mapped[int | None] = mapped_column()   # 1-4 ($ to $$$$)

    website_url: Mapped[str | None] = mapped_column(String(512))
    phone: Mapped[str | None] = mapped_column(String(32))

    location: Mapped["LayoverLocation"] = relationship(back_populates="activities")
