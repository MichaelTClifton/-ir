from fastapi import APIRouter, Query, HTTPException
from app.integrations.faa_notam import FAANotamClient, Notam

router = APIRouter(prefix="/notams", tags=["notams"])
_client = FAANotamClient()


@router.get("/location", summary="Fetch NOTAMs for an ICAO location")
async def notams_for_location(
    icao: str = Query(..., description="ICAO airport or FIR code", example="KJFK"),
    radius_nm: int = Query(default=25, ge=1, le=200, description="Search radius in NM"),
) -> list[Notam]:
    return await _client.get_notams_for_location(icao.upper(), radius_nm=radius_nm)


@router.get("/route", summary="Fetch NOTAMs for all airports along a route")
async def notams_for_route(
    icao_codes: list[str] = Query(
        ..., description="Ordered list of ICAO codes for the route", example=["KJFK", "EGLL"]
    ),
    radius_nm: int = Query(default=25, ge=1, le=100),
) -> list[Notam]:
    return await _client.get_notams_for_route(
        [c.upper() for c in icao_codes], radius_nm=radius_nm
    )


@router.get("/{notam_number}", summary="Fetch a single NOTAM by number")
async def get_notam(notam_number: str) -> Notam:
    result = await _client.get_notam_by_number(notam_number)
    if result is None:
        raise HTTPException(status_code=404, detail=f"NOTAM {notam_number} not found")
    return result
