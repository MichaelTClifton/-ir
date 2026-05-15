"""
NOAA Aviation Weather Center (AWC) REST API adapter.

Base URL: https://aviationweather.gov/api/data
No authentication required. Rate limit: ~60 req/min (unenforced but be polite).

Docs: https://aviationweather.gov/api/docs
"""

from dataclasses import dataclass, field
from datetime import datetime
import httpx
from app.config import settings


@dataclass
class Metar:
    station_id: str
    raw_text: str
    observation_time: datetime | None
    temp_c: float | None
    dewpoint_c: float | None
    wind_dir_deg: int | None
    wind_speed_kt: int | None
    wind_gust_kt: int | None
    visibility_sm: float | None
    altimeter_inhg: float | None
    sky_conditions: list[dict] = field(default_factory=list)   # [{"cover": "BKN", "base_ft": 2500}]
    flight_category: str | None = None   # VFR / MVFR / IFR / LIFR
    auto: bool = False


@dataclass
class Taf:
    station_id: str
    raw_text: str
    issue_time: datetime | None
    valid_from: datetime | None
    valid_to: datetime | None
    forecasts: list[dict] = field(default_factory=list)


@dataclass
class Sigmet:
    sigmet_id: str
    raw_text: str
    area_description: str | None
    hazard: str | None          # TURB, ICE, TS, VA, etc.
    valid_from: datetime | None
    valid_to: datetime | None
    altitude_low_ft: int | None
    altitude_high_ft: int | None
    coords: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class Pirep:
    raw_text: str
    aircraft_ref: str | None
    latitude: float | None
    longitude: float | None
    altitude_ft: int | None
    observation_time: datetime | None
    sky_conditions: str | None
    turbulence: str | None
    icing: str | None
    visibility_sm: float | None
    temperature_c: float | None


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


class AWCWeatherClient:
    """Async client for the NOAA Aviation Weather Center API."""

    def __init__(self) -> None:
        self._base = settings.awc_base_url

    async def get_metars(self, station_ids: list[str], hours_before_now: int = 2) -> list[Metar]:
        """
        Retrieve current METARs for the given ICAO station IDs.

        Args:
            station_ids: List of ICAO station codes, e.g. ["KJFK", "EGLL"]
            hours_before_now: How many hours back to search (default 2)
        """
        params = {
            "ids": ",".join(station_ids),
            "format": "json",
            "hours": hours_before_now,
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self._base}/metar", params=params)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data:
            sky = [
                {"cover": s.get("cover"), "base_ft": s.get("base")}
                for s in item.get("skyCondition", [])
            ]
            results.append(
                Metar(
                    station_id=item.get("stationId", ""),
                    raw_text=item.get("rawOb", ""),
                    observation_time=_parse_iso(item.get("obsTime")),
                    temp_c=item.get("temp"),
                    dewpoint_c=item.get("dewp"),
                    wind_dir_deg=item.get("wdir"),
                    wind_speed_kt=item.get("wspd"),
                    wind_gust_kt=item.get("wgst"),
                    visibility_sm=item.get("visib"),
                    altimeter_inhg=item.get("altim"),
                    sky_conditions=sky,
                    flight_category=item.get("fltcat"),
                    auto=item.get("auto", False),
                )
            )
        return results

    async def get_tafs(self, station_ids: list[str]) -> list[Taf]:
        """Retrieve current TAFs for the given ICAO station IDs."""
        params = {"ids": ",".join(station_ids), "format": "json"}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self._base}/taf", params=params)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data:
            results.append(
                Taf(
                    station_id=item.get("stationId", ""),
                    raw_text=item.get("rawTAF", ""),
                    issue_time=_parse_iso(item.get("issueTime")),
                    valid_from=_parse_iso(item.get("validTimeFrom")),
                    valid_to=_parse_iso(item.get("validTimeTo")),
                    forecasts=item.get("fcsts", []),
                )
            )
        return results

    async def get_sigmets(self, region: str = "all") -> list[Sigmet]:
        """
        Retrieve active SIGMETs.

        Args:
            region: "us" for domestic US, "intl" for international, "all" for both
        """
        params: dict = {"format": "json"}
        if region != "all":
            params["type"] = region

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self._base}/sigmet", params=params)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data:
            coords_raw = item.get("coords", "")
            coords: list[tuple[float, float]] = []
            if coords_raw:
                for pair in coords_raw.strip().split():
                    try:
                        lat, lon = pair.split(",")
                        coords.append((float(lat), float(lon)))
                    except ValueError:
                        continue

            results.append(
                Sigmet(
                    sigmet_id=item.get("sigmetId", ""),
                    raw_text=item.get("rawSigmet", ""),
                    area_description=item.get("areaDesc"),
                    hazard=item.get("hazard"),
                    valid_from=_parse_iso(item.get("validTimeFrom")),
                    valid_to=_parse_iso(item.get("validTimeTo")),
                    altitude_low_ft=item.get("altitudeLow1"),
                    altitude_high_ft=item.get("altitudeHigh1"),
                    coords=coords,
                )
            )
        return results

    async def get_pireps(
        self,
        station_id: str | None = None,
        radius_nm: int | None = None,
        hours_before_now: int = 3,
    ) -> list[Pirep]:
        """
        Retrieve PIREPs (pilot reports).

        Args:
            station_id: Anchor station for radius search (optional)
            radius_nm: Radius in nautical miles around station_id (optional)
            hours_before_now: How many hours back to search
        """
        params: dict = {"format": "json", "age": hours_before_now}
        if station_id:
            params["id"] = station_id
        if radius_nm and station_id:
            params["distance"] = radius_nm

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self._base}/pirep", params=params)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data:
            results.append(
                Pirep(
                    raw_text=item.get("rawOb", ""),
                    aircraft_ref=item.get("acType"),
                    latitude=item.get("lat"),
                    longitude=item.get("lon"),
                    altitude_ft=item.get("altitude"),
                    observation_time=_parse_iso(item.get("obsTime")),
                    sky_conditions=item.get("skyCondition"),
                    turbulence=item.get("turbulence"),
                    icing=item.get("icing"),
                    visibility_sm=item.get("visib"),
                    temperature_c=item.get("temp"),
                )
            )
        return results

    async def get_winds_aloft(self, station_ids: list[str]) -> list[dict]:
        """
        Retrieve winds and temperatures aloft forecast data.

        Returns raw JSON dicts; structure varies by pressure level.
        """
        params = {"ids": ",".join(station_ids), "format": "json"}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self._base}/windtemp", params=params)
            resp.raise_for_status()
            return resp.json()
