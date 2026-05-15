from fastapi import APIRouter, Query
from app.services.weather_brief import WeatherBriefingService, WeatherBriefing

router = APIRouter(prefix="/weather", tags=["weather"])
_svc = WeatherBriefingService()


@router.get("/briefing", response_model=None, summary="Generate pre-flight weather briefing")
async def weather_briefing(
    departure: str = Query(..., description="Departure ICAO code", example="KJFK"),
    arrival: str = Query(..., description="Arrival ICAO code", example="EGLL"),
    alternates: list[str] = Query(default=[], description="Alternate airport ICAO codes"),
    flight_id: int | None = Query(default=None),
) -> WeatherBriefing:
    return await _svc.generate(
        departure_icao=departure.upper(),
        arrival_icao=arrival.upper(),
        alternate_icaos=[a.upper() for a in alternates],
        flight_id=flight_id,
    )


@router.get("/metar", summary="Fetch current METARs")
async def get_metars(
    stations: list[str] = Query(..., description="ICAO station codes", example=["KJFK", "KBOS"]),
    hours: int = Query(default=2, ge=1, le=24),
):
    from app.integrations.awc_weather import AWCWeatherClient
    client = AWCWeatherClient()
    return await client.get_metars([s.upper() for s in stations], hours_before_now=hours)


@router.get("/taf", summary="Fetch current TAFs")
async def get_tafs(
    stations: list[str] = Query(..., description="ICAO station codes"),
):
    from app.integrations.awc_weather import AWCWeatherClient
    client = AWCWeatherClient()
    return await client.get_tafs([s.upper() for s in stations])


@router.get("/sigmet", summary="Fetch active SIGMETs")
async def get_sigmets(
    region: str = Query(default="all", description="Filter: 'us', 'intl', or 'all'"),
):
    from app.integrations.awc_weather import AWCWeatherClient
    client = AWCWeatherClient()
    return await client.get_sigmets(region=region)
