"""
Weather briefing service.

Aggregates data from NOAA AWC to produce a structured pre-flight weather package
covering departure, destination, alternates, and the en-route corridor.
"""

from dataclasses import dataclass, field
from datetime import datetime
from app.integrations.awc_weather import AWCWeatherClient, Metar, Taf, Sigmet, Pirep


@dataclass
class WeatherBriefing:
    generated_at: datetime
    flight_id: int | None
    departure_icao: str
    arrival_icao: str
    alternate_icaos: list[str]

    departure_metar: Metar | None = None
    arrival_metar: Metar | None = None
    alternate_metars: list[Metar] = field(default_factory=list)

    departure_taf: Taf | None = None
    arrival_taf: Taf | None = None
    alternate_tafs: list[Taf] = field(default_factory=list)

    sigmets: list[Sigmet] = field(default_factory=list)
    pireps: list[Pirep] = field(default_factory=list)
    winds_aloft: list[dict] = field(default_factory=list)

    # Dispatch flags (set by _assess below)
    go_nogo_flag: str = "REVIEW"   # GO / NOGO / REVIEW
    warnings: list[str] = field(default_factory=list)


class WeatherBriefingService:

    def __init__(self) -> None:
        self._awc = AWCWeatherClient()

    async def generate(
        self,
        departure_icao: str,
        arrival_icao: str,
        alternate_icaos: list[str] | None = None,
        flight_id: int | None = None,
    ) -> WeatherBriefing:
        alternates = alternate_icaos or []
        all_stations = list({departure_icao, arrival_icao, *alternates})

        metars, tafs, sigmets, pireps, winds = await _gather(self._awc, all_stations, departure_icao)

        metar_by_station = {m.station_id: m for m in metars}
        taf_by_station = {t.station_id: t for t in tafs}

        briefing = WeatherBriefing(
            generated_at=datetime.utcnow(),
            flight_id=flight_id,
            departure_icao=departure_icao,
            arrival_icao=arrival_icao,
            alternate_icaos=alternates,
            departure_metar=metar_by_station.get(departure_icao),
            arrival_metar=metar_by_station.get(arrival_icao),
            alternate_metars=[metar_by_station[a] for a in alternates if a in metar_by_station],
            departure_taf=taf_by_station.get(departure_icao),
            arrival_taf=taf_by_station.get(arrival_icao),
            alternate_tafs=[taf_by_station[a] for a in alternates if a in taf_by_station],
            sigmets=sigmets,
            pireps=pireps,
            winds_aloft=winds,
        )
        _assess(briefing)
        return briefing


async def _gather(
    client: AWCWeatherClient,
    stations: list[str],
    dep_station: str,
) -> tuple:
    """Fetch all weather data types concurrently."""
    import asyncio
    metars_t = client.get_metars(stations)
    tafs_t = client.get_tafs(stations)
    sigmets_t = client.get_sigmets()
    pireps_t = client.get_pireps(station_id=dep_station, radius_nm=250)
    winds_t = client.get_winds_aloft(stations)

    results = await asyncio.gather(metars_t, tafs_t, sigmets_t, pireps_t, winds_t)
    return results


def _assess(briefing: WeatherBriefing) -> None:
    """
    Apply simple go/no-go decision logic based on IFR categories and active SIGMETs.

    This is a dispatch aid, not a substitute for qualified dispatch/crew review.
    """
    warnings: list[str] = []

    for label, metar in [
        ("Departure", briefing.departure_metar),
        ("Arrival", briefing.arrival_metar),
    ]:
        if metar is None:
            warnings.append(f"{label} METAR unavailable — verify conditions manually")
            continue
        cat = metar.flight_category or ""
        if cat == "LIFR":
            warnings.append(f"{label} ({metar.station_id}): LIFR conditions — {metar.raw_text}")
        elif cat == "IFR":
            warnings.append(f"{label} ({metar.station_id}): IFR conditions")

    convective_sigmets = [s for s in briefing.sigmets if s.hazard in ("TS", "SEV TURB", "VA")]
    if convective_sigmets:
        warnings.append(
            f"{len(convective_sigmets)} active SIGMET(s) affecting route: "
            + ", ".join(s.sigmet_id for s in convective_sigmets)
        )

    if not warnings:
        briefing.go_nogo_flag = "GO"
    elif any("LIFR" in w for w in warnings):
        briefing.go_nogo_flag = "NOGO"
    else:
        briefing.go_nogo_flag = "REVIEW"

    briefing.warnings = warnings
