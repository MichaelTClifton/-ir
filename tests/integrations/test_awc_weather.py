"""
Unit tests for the NOAA AWC weather adapter.

Uses pytest-httpx to mock outbound HTTP calls so tests run without network access.
"""

import re
import pytest
from pytest_httpx import HTTPXMock
from app.integrations.awc_weather import AWCWeatherClient


SAMPLE_METAR = [
    {
        "stationId": "KJFK",
        "rawOb": "KJFK 151851Z 27015KT 10SM FEW045 22/10 A2992",
        "obsTime": "2026-05-15T18:51:00Z",
        "temp": 22.0,
        "dewp": 10.0,
        "wdir": 270,
        "wspd": 15,
        "wgst": None,
        "visib": 10.0,
        "altim": 29.92,
        "skyCondition": [{"cover": "FEW", "base": 4500}],
        "fltcat": "VFR",
        "auto": False,
    }
]

SAMPLE_TAF = [
    {
        "stationId": "KJFK",
        "rawTAF": "KJFK 151720Z 1518/1624 27012KT P6SM FEW045",
        "issueTime": "2026-05-15T17:20:00Z",
        "validTimeFrom": "2026-05-15T18:00:00Z",
        "validTimeTo": "2026-05-16T00:00:00Z",
        "fcsts": [],
    }
]

SAMPLE_SIGMET = [
    {
        "sigmetId": "WSUS31 KKCI 151855",
        "rawSigmet": "CONVECTIVE SIGMET 15C VALID UNTIL 2055Z",
        "areaDesc": "AREA OVR MIDWEST",
        "hazard": "TS",
        "validTimeFrom": "2026-05-15T18:55:00Z",
        "validTimeTo": "2026-05-15T20:55:00Z",
        "altitudeLow1": None,
        "altitudeHigh1": 45000,
        "coords": "40.5,-90.2 41.0,-89.5",
    }
]


@pytest.mark.asyncio
async def test_get_metars_parses_response(httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=re.compile(r"https://aviationweather\.gov/api/data/metar"),
        json=SAMPLE_METAR,
    )
    client = AWCWeatherClient()
    metars = await client.get_metars(["KJFK"])

    assert len(metars) == 1
    m = metars[0]
    assert m.station_id == "KJFK"
    assert m.temp_c == 22.0
    assert m.wind_speed_kt == 15
    assert m.flight_category == "VFR"
    assert len(m.sky_conditions) == 1
    assert m.sky_conditions[0]["cover"] == "FEW"
    assert m.sky_conditions[0]["base_ft"] == 4500


@pytest.mark.asyncio
async def test_get_tafs_parses_response(httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=re.compile(r"https://aviationweather\.gov/api/data/taf"),
        json=SAMPLE_TAF,
    )
    client = AWCWeatherClient()
    tafs = await client.get_tafs(["KJFK"])

    assert len(tafs) == 1
    t = tafs[0]
    assert t.station_id == "KJFK"
    assert t.issue_time is not None
    assert "KJFK" in t.raw_text


@pytest.mark.asyncio
async def test_get_sigmets_parses_hazard_and_coords(httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=re.compile(r"https://aviationweather\.gov/api/data/sigmet"),
        json=SAMPLE_SIGMET,
    )
    client = AWCWeatherClient()
    sigmets = await client.get_sigmets()

    assert len(sigmets) == 1
    s = sigmets[0]
    assert s.hazard == "TS"
    assert s.altitude_high_ft == 45000
    assert len(s.coords) == 2
    assert s.coords[0] == (40.5, -90.2)


@pytest.mark.asyncio
async def test_get_metars_empty_response(httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=re.compile(r"https://aviationweather\.gov/api/data/metar"),
        json=[],
    )
    client = AWCWeatherClient()
    metars = await client.get_metars(["ZZZZ"])
    assert metars == []
