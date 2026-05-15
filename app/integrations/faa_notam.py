"""
FAA NOTAM API adapter.

Base URL: https://external-api.faa.gov/notamapi/v1/notams
Free with API key — register at https://api.faa.gov/

NOTAM types returned:
  D  — Local NOTAM (airport/airspace)
  FDC — Flight Data Center (regulatory, charts)
  INTL — International Class I/II
  LMNS — Laser notices

Docs: https://api.faa.gov/s/article/NOTAMs-Developer-FAQ
"""

from dataclasses import dataclass, field
from datetime import datetime
import httpx
from app.config import settings


@dataclass
class Notam:
    notam_number: str
    classification: str     # DOMESTIC / INTERNATIONAL / FDC
    account_id: str         # ICAO facility (e.g. KJFK)
    issue_date: datetime | None
    effective_start: datetime | None
    effective_end: datetime | None
    notam_type: str | None  # N=new, R=replace, C=cancel
    purpose: str | None     # NBO, BO, O, M, etc.
    scope: str | None       # A=aerodrome, E=enroute, W=warning, etc.
    lower_limit: str | None
    upper_limit: str | None
    icao_message: str | None
    traditional_message: str | None
    affected_fir: str | None
    keywords: list[str] = field(default_factory=list)


def _parse_faa_time(ts: str | None) -> datetime | None:
    if not ts:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(ts, fmt).replace(tzinfo=__import__("datetime").timezone.utc)
        except ValueError:
            continue
    return None


class FAANotamClient:
    """
    Async client for the FAA NOTAM API.

    Handles pagination automatically — the FAA API returns max 1000 results per page.
    """

    def __init__(self) -> None:
        self._base = settings.faa_notam_base_url
        self._key = settings.faa_notam_api_key

    @property
    def _headers(self) -> dict[str, str]:
        return {"client_id": self._key, "Accept": "application/json"}

    def _parse_notam(self, item: dict) -> Notam:
        props = item.get("properties", {})
        core = props.get("coreNOTAMData", {})
        notam = core.get("notam", {})
        geom = props.get("geometry", {})

        keywords: list[str] = []
        for kw in notam.get("keyword", []):
            if isinstance(kw, str):
                keywords.append(kw)
            elif isinstance(kw, dict):
                keywords.append(kw.get("name", ""))

        return Notam(
            notam_number=notam.get("id", ""),
            classification=notam.get("classification", ""),
            account_id=notam.get("accountId", ""),
            issue_date=_parse_faa_time(notam.get("issued")),
            effective_start=_parse_faa_time(notam.get("effectiveStart")),
            effective_end=_parse_faa_time(notam.get("effectiveEnd")),
            notam_type=notam.get("type"),
            purpose=notam.get("purpose"),
            scope=notam.get("scope"),
            lower_limit=notam.get("minimumAlt", {}).get("code") if isinstance(notam.get("minimumAlt"), dict) else None,
            upper_limit=notam.get("maximumAlt", {}).get("code") if isinstance(notam.get("maximumAlt"), dict) else None,
            icao_message=notam.get("icaoMessage"),
            traditional_message=notam.get("traditionalMessage"),
            affected_fir=geom.get("geometryAffectedFIR"),
            keywords=keywords,
        )

    async def get_notams_for_location(
        self,
        icao_code: str,
        radius_nm: int = 25,
        page_size: int = 1000,
    ) -> list[Notam]:
        """
        Retrieve all active NOTAMs within radius_nm of an ICAO location code.

        Args:
            icao_code: ICAO airport or FIR code, e.g. "KJFK" or "KZNY"
            radius_nm: Search radius in nautical miles
            page_size: Results per page (max 1000)
        """
        results: list[Notam] = []
        page_num = 1

        async with httpx.AsyncClient(timeout=30, headers=self._headers) as client:
            while True:
                params = {
                    "icaoLocation": icao_code,
                    "radius": radius_nm,
                    "pageSize": page_size,
                    "pageNum": page_num,
                    "sortBy": "effectiveStart",
                    "sortOrder": "Asc",
                }
                resp = await client.get(self._base, params=params)
                resp.raise_for_status()
                data = resp.json()

                items = data.get("items", [])
                for item in items:
                    results.append(self._parse_notam(item))

                total_count = data.get("totalCount", 0)
                if len(results) >= total_count or not items:
                    break
                page_num += 1

        return results

    async def get_notams_for_route(self, icao_codes: list[str], radius_nm: int = 25) -> list[Notam]:
        """
        Retrieve NOTAMs for all airports/waypoints along a route.

        Deduplicates by NOTAM number across all locations.
        """
        seen: set[str] = set()
        all_notams: list[Notam] = []

        for icao in icao_codes:
            notams = await self.get_notams_for_location(icao, radius_nm=radius_nm)
            for n in notams:
                if n.notam_number not in seen:
                    seen.add(n.notam_number)
                    all_notams.append(n)

        return all_notams

    async def get_notam_by_number(self, notam_number: str) -> Notam | None:
        """Retrieve a single NOTAM by its identifier number."""
        params = {"notamNumber": notam_number}
        async with httpx.AsyncClient(timeout=15, headers=self._headers) as client:
            resp = await client.get(self._base, params=params)
            resp.raise_for_status()
            data = resp.json()
            items = data.get("items", [])
            if not items:
                return None
            return self._parse_notam(items[0])
