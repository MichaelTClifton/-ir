"""
OurAirports database adapter.

Source: https://ourairports.com/data/ (CC0 public domain)
Downloads and caches CSV files locally, then provides fast in-memory lookups.

CSV files used:
  airports.csv   — airport metadata (ICAO, IATA, lat/lon, elevation, type)
  runways.csv    — runway data keyed by airport_ref
  frequencies.csv — COM/NAV frequencies keyed by airport_ref

Refresh cadence: monthly is sufficient (airport data changes slowly).
"""

import csv
import io
import math
from dataclasses import dataclass, field
from pathlib import Path
import httpx
from app.config import settings


_CACHE_DIR = Path("/tmp/ourairports")
_CSV_FILES = {
    "airports": "airports.csv",
    "runways": "runways.csv",
    "frequencies": "frequencies.csv",
}


@dataclass
class AirportInfo:
    id: str
    icao: str
    iata: str | None
    name: str
    airport_type: str      # large_airport, medium_airport, small_airport, heliport, seaplane_base
    latitude: float
    longitude: float
    elevation_ft: int | None
    continent: str | None
    country_code: str      # ISO-3166-1 alpha-2
    region_code: str | None
    municipality: str | None
    scheduled_service: bool
    wikipedia_url: str | None
    keywords: list[str] = field(default_factory=list)
    runways: list[dict] = field(default_factory=list)
    frequencies: list[dict] = field(default_factory=list)


def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles."""
    R = 3440.065  # Earth radius in NM
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


class OurAirportsClient:
    """
    Airport database client backed by OurAirports CSV data.

    Usage:
        client = OurAirportsClient()
        await client.ensure_loaded()
        airport = client.get_by_icao("KJFK")
        nearby = client.find_within_radius(40.63, -73.78, radius_nm=50)
    """

    def __init__(self) -> None:
        self._airports: dict[str, AirportInfo] = {}       # keyed by ICAO
        self._by_iata: dict[str, AirportInfo] = {}        # keyed by IATA
        self._loaded = False

    async def ensure_loaded(self, force_refresh: bool = False) -> None:
        """Download and parse CSV files if not already in memory."""
        if self._loaded and not force_refresh:
            return
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        await self._download_csvs(force_refresh)
        self._parse()
        self._loaded = True

    async def _download_csvs(self, force: bool) -> None:
        async with httpx.AsyncClient(timeout=60) as client:
            for key, filename in _CSV_FILES.items():
                dest = _CACHE_DIR / filename
                if dest.exists() and not force:
                    continue
                url = f"{settings.ourairports_base_url}/{filename}"
                resp = await client.get(url)
                resp.raise_for_status()
                dest.write_bytes(resp.content)

    def _parse(self) -> None:
        runways_by_airport_id: dict[str, list[dict]] = {}
        freqs_by_airport_id: dict[str, list[dict]] = {}

        runway_path = _CACHE_DIR / _CSV_FILES["runways"]
        if runway_path.exists():
            with open(runway_path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    aid = row.get("airport_ref", "")
                    runways_by_airport_id.setdefault(aid, []).append({
                        "ident": row.get("le_ident"),
                        "length_ft": _int(row.get("length_ft")),
                        "width_ft": _int(row.get("width_ft")),
                        "surface": row.get("surface"),
                        "lighted": row.get("lighted") == "1",
                        "closed": row.get("closed") == "1",
                    })

        freq_path = _CACHE_DIR / _CSV_FILES["frequencies"]
        if freq_path.exists():
            with open(freq_path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    aid = row.get("airport_ref", "")
                    freqs_by_airport_id.setdefault(aid, []).append({
                        "type": row.get("type"),
                        "description": row.get("description"),
                        "frequency_mhz": row.get("frequency_mhz"),
                    })

        airport_path = _CACHE_DIR / _CSV_FILES["airports"]
        with open(airport_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                icao = row.get("ident", "").strip().upper()
                iata = row.get("iata_code", "").strip().upper() or None
                if not icao:
                    continue

                aid = row.get("id", "")
                lat = _float(row.get("latitude_deg"))
                lon = _float(row.get("longitude_deg"))
                if lat is None or lon is None:
                    continue

                keywords_raw = row.get("keywords", "")
                keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()]

                info = AirportInfo(
                    id=aid,
                    icao=icao,
                    iata=iata,
                    name=row.get("name", ""),
                    airport_type=row.get("type", ""),
                    latitude=lat,
                    longitude=lon,
                    elevation_ft=_int(row.get("elevation_ft")),
                    continent=row.get("continent"),
                    country_code=row.get("iso_country", ""),
                    region_code=row.get("iso_region"),
                    municipality=row.get("municipality"),
                    scheduled_service=row.get("scheduled_service") == "yes",
                    wikipedia_url=row.get("wikipedia_link") or None,
                    keywords=keywords,
                    runways=runways_by_airport_id.get(aid, []),
                    frequencies=freqs_by_airport_id.get(aid, []),
                )
                self._airports[icao] = info
                if iata:
                    self._by_iata[iata] = info

    # ── Public lookup API ────────────────────────────────────────────────────

    def get_by_icao(self, icao: str) -> AirportInfo | None:
        return self._airports.get(icao.upper())

    def get_by_iata(self, iata: str) -> AirportInfo | None:
        return self._by_iata.get(iata.upper())

    def find_within_radius(
        self,
        lat: float,
        lon: float,
        radius_nm: float,
        airport_types: list[str] | None = None,
    ) -> list[tuple[float, AirportInfo]]:
        """
        Find airports within radius_nm of (lat, lon).

        Returns list of (distance_nm, AirportInfo) sorted by distance ascending.
        """
        results: list[tuple[float, AirportInfo]] = []
        for info in self._airports.values():
            if airport_types and info.airport_type not in airport_types:
                continue
            dist = _haversine_nm(lat, lon, info.latitude, info.longitude)
            if dist <= radius_nm:
                results.append((dist, info))
        results.sort(key=lambda x: x[0])
        return results

    def find_alternates(
        self, icao: str, radius_nm: float = 100, min_runway_ft: int = 5000
    ) -> list[tuple[float, AirportInfo]]:
        """
        Find suitable alternate airports within radius of a given airport.

        Filters to airports with at least one runway >= min_runway_ft.
        """
        origin = self.get_by_icao(icao)
        if not origin:
            return []

        candidates = self.find_within_radius(
            origin.latitude,
            origin.longitude,
            radius_nm,
            airport_types=["large_airport", "medium_airport"],
        )
        results = []
        for dist, airport in candidates:
            if airport.icao == icao:
                continue
            has_long_enough_runway = any(
                (r.get("length_ft") or 0) >= min_runway_ft
                for r in airport.runways
            )
            if has_long_enough_runway:
                results.append((dist, airport))
        return results

    @property
    def loaded_count(self) -> int:
        return len(self._airports)


def _int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _float(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None
