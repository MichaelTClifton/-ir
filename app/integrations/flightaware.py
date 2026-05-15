"""
FlightAware AeroAPI v4 adapter.

Base URL: https://aeroapi.flightaware.com/aeroapi
Authentication: x-apikey header
Pricing: tiered usage-based billing (~$0.005/call on personal tier)

Registration: https://www.flightaware.com/commercial/aeroapi/

Key capabilities:
  - Live aircraft tracking (ADS-B + MLAT + radar)
  - Flight history and status
  - Airport arrival/departure boards
  - Aircraft registration lookup
  - En-route traffic for an airport pair

Docs: https://www.flightaware.com/aeroapi/portal/documentation
"""

from dataclasses import dataclass, field
from datetime import datetime
import httpx
from app.config import settings


@dataclass
class LivePosition:
    ident: str               # Tail number or call sign
    fa_flight_id: str | None
    latitude: float | None
    longitude: float | None
    altitude_ft: int | None  # Pressure altitude
    groundspeed_kt: int | None
    true_heading: int | None
    timestamp: datetime | None
    origin_icao: str | None
    destination_icao: str | None
    route: str | None


@dataclass
class FlightStatus:
    fa_flight_id: str
    ident: str
    origin_icao: str | None
    destination_icao: str | None
    scheduled_off: datetime | None   # Scheduled departure (wheels up)
    actual_off: datetime | None
    scheduled_on: datetime | None    # Scheduled arrival (wheels on)
    actual_on: datetime | None
    status: str | None               # Scheduled, En Route, Arrived, Cancelled, etc.
    progress_percent: int | None
    route: str | None
    aircraft_type: str | None
    filed_altitude: int | None
    filed_airspeed_ktas: int | None
    filed_ete: str | None            # HH:MM estimated en route time


@dataclass
class AirportBoard:
    arrivals: list[FlightStatus] = field(default_factory=list)
    departures: list[FlightStatus] = field(default_factory=list)


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_flight(data: dict) -> FlightStatus:
    return FlightStatus(
        fa_flight_id=data.get("fa_flight_id", ""),
        ident=data.get("ident", ""),
        origin_icao=data.get("origin", {}).get("code") if data.get("origin") else None,
        destination_icao=data.get("destination", {}).get("code") if data.get("destination") else None,
        scheduled_off=_parse_iso(data.get("scheduled_off")),
        actual_off=_parse_iso(data.get("actual_off")),
        scheduled_on=_parse_iso(data.get("scheduled_on")),
        actual_on=_parse_iso(data.get("actual_on")),
        status=data.get("status"),
        progress_percent=data.get("progress_percent"),
        route=data.get("route"),
        aircraft_type=data.get("aircraft_type"),
        filed_altitude=data.get("filed_altitude"),
        filed_airspeed_ktas=data.get("filed_airspeed_ktas"),
        filed_ete=data.get("filed_ete"),
    )


class FlightAwareClient:
    """Async client for FlightAware AeroAPI v4."""

    def __init__(self) -> None:
        self._base = settings.flightaware_base_url
        self._headers = {
            "x-apikey": settings.flightaware_api_key,
            "Accept": "application/json; charset=UTF-8",
        }

    async def get_live_position(self, tail_number: str) -> LivePosition | None:
        """
        Get current live position of an aircraft by tail number (N-number or registration).

        Returns None if the aircraft is not currently airborne or not tracked.
        """
        url = f"{self._base}/aircraft/{tail_number}/last_flight"
        async with httpx.AsyncClient(timeout=15, headers=self._headers) as client:
            resp = await client.get(url)
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json()

        # Fetch live track for that flight
        fa_id = data.get("fa_flight_id")
        if not fa_id:
            return None

        return await self._get_position_for_flight(fa_id, data)

    async def _get_position_for_flight(self, fa_flight_id: str, flight_data: dict) -> LivePosition:
        url = f"{self._base}/flights/{fa_flight_id}/track"
        async with httpx.AsyncClient(timeout=15, headers=self._headers) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            track = resp.json()

        positions = track.get("positions", [])
        latest = positions[-1] if positions else {}

        return LivePosition(
            ident=flight_data.get("ident", ""),
            fa_flight_id=fa_flight_id,
            latitude=latest.get("latitude"),
            longitude=latest.get("longitude"),
            altitude_ft=latest.get("altitude"),
            groundspeed_kt=latest.get("groundspeed"),
            true_heading=latest.get("heading"),
            timestamp=_parse_iso(latest.get("timestamp")),
            origin_icao=flight_data.get("origin", {}).get("code") if flight_data.get("origin") else None,
            destination_icao=flight_data.get("destination", {}).get("code") if flight_data.get("destination") else None,
            route=flight_data.get("route"),
        )

    async def get_flight_status(self, tail_number: str, max_pages: int = 1) -> list[FlightStatus]:
        """
        Retrieve recent and upcoming flights for an aircraft tail number.

        Args:
            tail_number: Aircraft registration / tail number
            max_pages: How many pages of results to retrieve (15 flights per page)
        """
        url = f"{self._base}/flights/{tail_number}"
        results = []
        cursor = None

        async with httpx.AsyncClient(timeout=20, headers=self._headers) as client:
            for _ in range(max_pages):
                params: dict = {}
                if cursor:
                    params["cursor"] = cursor
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()

                for flight in data.get("flights", []):
                    results.append(_parse_flight(flight))

                cursor = data.get("links", {}).get("next")
                if not cursor:
                    break

        return results

    async def get_airport_arrivals(
        self, icao: str, start: datetime | None = None, max_pages: int = 1
    ) -> list[FlightStatus]:
        """Get recent/upcoming arrivals at an airport."""
        url = f"{self._base}/airports/{icao}/flights/arrivals"
        return await self._fetch_board(url, max_pages)

    async def get_airport_departures(
        self, icao: str, max_pages: int = 1
    ) -> list[FlightStatus]:
        """Get recent/upcoming departures from an airport."""
        url = f"{self._base}/airports/{icao}/flights/departures"
        return await self._fetch_board(url, max_pages)

    async def _fetch_board(self, url: str, max_pages: int) -> list[FlightStatus]:
        results = []
        cursor = None
        async with httpx.AsyncClient(timeout=20, headers=self._headers) as client:
            for _ in range(max_pages):
                params: dict = {}
                if cursor:
                    params["cursor"] = cursor
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
                for flight in data.get("arrivals", data.get("departures", [])):
                    results.append(_parse_flight(flight))
                cursor = data.get("links", {}).get("next")
                if not cursor:
                    break
        return results

    async def search_flights(
        self,
        origin_icao: str | None = None,
        destination_icao: str | None = None,
        aircraft_type: str | None = None,
    ) -> list[FlightStatus]:
        """Search for flights matching origin/destination/aircraft type criteria."""
        query_parts = []
        if origin_icao:
            query_parts.append(f"origin {origin_icao}")
        if destination_icao:
            query_parts.append(f"destination {destination_icao}")
        if aircraft_type:
            query_parts.append(f"type {aircraft_type}")

        url = f"{self._base}/flights/search"
        params = {"query": " ".join(query_parts)} if query_parts else {}

        async with httpx.AsyncClient(timeout=20, headers=self._headers) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        return [_parse_flight(f) for f in data.get("flights", [])]
