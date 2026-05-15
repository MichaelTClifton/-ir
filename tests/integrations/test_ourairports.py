"""
Unit tests for the OurAirports adapter.

Injects a minimal CSV fixture into the cache directory so no network calls are made.
"""

import pytest
from pathlib import Path
from app.integrations.ourairports import OurAirportsClient, _CACHE_DIR


AIRPORTS_CSV = """\
id,ident,type,name,latitude_deg,longitude_deg,elevation_ft,continent,iso_country,iso_region,municipality,scheduled_service,gps_code,iata_code,local_code,home_link,wikipedia_link,keywords
6523,KJFK,large_airport,John F Kennedy International Airport,40.63972222,-73.77888889,13,NA,US,US-NY,New York,yes,KJFK,JFK,JFK,,https://en.wikipedia.org/wiki/John_F._Kennedy_International_Airport,
302218,EGLL,large_airport,London Heathrow Airport,51.4775,-0.461389,83,EU,GB,GB-ENG,London,yes,EGLL,LHR,,,https://en.wikipedia.org/wiki/Heathrow_Airport,
"""

RUNWAYS_CSV = """\
id,airport_ref,airport_ident,length_ft,width_ft,surface,lighted,closed,le_ident,le_latitude_deg,le_longitude_deg,le_elevation_ft,le_heading_degT,le_displaced_threshold_ft,he_ident,he_latitude_deg,he_longitude_deg,he_elevation_ft,he_heading_degT,he_displaced_threshold_ft
207193,6523,KJFK,14511,200,ASP,1,0,04L,,,,40,,22R,,,,220,
207194,6523,KJFK,11351,150,ASP,1,0,04R,,,,40,,22L,,,,220,
"""

FREQUENCIES_CSV = """\
id,airport_ref,airport_ident,type,description,frequency_mhz
84831,6523,KJFK,ATIS,ATIS,128.725
"""


@pytest.fixture(autouse=True)
def inject_csv_fixtures(tmp_path, monkeypatch):
    """Write fixture CSVs to the cache dir instead of downloading."""
    monkeypatch.setattr("app.integrations.ourairports._CACHE_DIR", tmp_path)
    (tmp_path / "airports.csv").write_text(AIRPORTS_CSV, encoding="utf-8")
    (tmp_path / "runways.csv").write_text(RUNWAYS_CSV, encoding="utf-8")
    (tmp_path / "frequencies.csv").write_text(FREQUENCIES_CSV, encoding="utf-8")


@pytest.mark.asyncio
async def test_ensure_loaded_populates_airports():
    client = OurAirportsClient()
    await client.ensure_loaded()
    assert client.loaded_count == 2


@pytest.mark.asyncio
async def test_get_by_icao_returns_correct_airport():
    client = OurAirportsClient()
    await client.ensure_loaded()

    jfk = client.get_by_icao("KJFK")
    assert jfk is not None
    assert jfk.name == "John F Kennedy International Airport"
    assert jfk.iata == "JFK"
    assert abs(jfk.latitude - 40.639) < 0.01
    assert jfk.country_code == "US"


@pytest.mark.asyncio
async def test_get_by_iata_returns_correct_airport():
    client = OurAirportsClient()
    await client.ensure_loaded()

    lhr = client.get_by_iata("LHR")
    assert lhr is not None
    assert lhr.icao == "EGLL"


@pytest.mark.asyncio
async def test_runways_attached_to_airport():
    client = OurAirportsClient()
    await client.ensure_loaded()

    jfk = client.get_by_icao("KJFK")
    assert jfk is not None
    assert len(jfk.runways) == 2
    runway_idents = {r["ident"] for r in jfk.runways}
    assert "04L" in runway_idents


@pytest.mark.asyncio
async def test_find_within_radius_returns_nearby():
    client = OurAirportsClient()
    await client.ensure_loaded()

    # Search near JFK — should find JFK itself
    results = client.find_within_radius(40.63, -73.77, radius_nm=10)
    icaos = [info.icao for _, info in results]
    assert "KJFK" in icaos


@pytest.mark.asyncio
async def test_find_within_radius_excludes_distant():
    client = OurAirportsClient()
    await client.ensure_loaded()

    # Very small radius near JFK — Heathrow (EGLL) in London should not appear
    results = client.find_within_radius(40.63, -73.77, radius_nm=50)
    icaos = [info.icao for _, info in results]
    assert "EGLL" not in icaos


@pytest.mark.asyncio
async def test_get_by_icao_unknown_returns_none():
    client = OurAirportsClient()
    await client.ensure_loaded()

    result = client.get_by_icao("ZZZZ")
    assert result is None
