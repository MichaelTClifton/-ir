"""Tests for the FAA Part 117 / EASA FTL duty time compliance service."""

from datetime import datetime, timezone, timedelta
import pytest
from app.services.duty_time import DutyTimeService, FTLFramework


def utc(dt_str: str) -> datetime:
    return datetime.fromisoformat(dt_str).replace(tzinfo=timezone.utc)


svc = DutyTimeService()


def test_faa_117_legal_assignment():
    result = svc.check_duty_legality(
        framework=FTLFramework.FAA_117,
        proposed_fdp_start=utc("2026-05-16T06:00:00"),
        proposed_fdp_end=utc("2026-05-16T13:00:00"),   # 7h FDP
        flight_time_in_fdp_hours=6.5,
        flight_time_last_24h=0.0,
        flight_time_last_28days=50.0,
        flight_time_last_365days=600.0,
    )
    assert result.legal is True
    assert result.violations == []


def test_faa_117_fdp_exceeds_limit():
    result = svc.check_duty_legality(
        framework=FTLFramework.FAA_117,
        proposed_fdp_start=utc("2026-05-16T06:00:00"),
        proposed_fdp_end=utc("2026-05-16T17:00:00"),   # 11h FDP — exceeds 9h baseline
        flight_time_in_fdp_hours=9.5,
    )
    assert result.legal is False
    assert any("FDP" in v for v in result.violations)


def test_faa_117_24h_flight_time_exceeded():
    result = svc.check_duty_legality(
        framework=FTLFramework.FAA_117,
        proposed_fdp_start=utc("2026-05-16T06:00:00"),
        proposed_fdp_end=utc("2026-05-16T13:00:00"),
        flight_time_in_fdp_hours=5.0,
        flight_time_last_24h=4.0,   # 5+4=9 > 8h limit
    )
    assert result.legal is False
    assert any("24h" in v for v in result.violations)


def test_faa_117_28day_limit_exceeded():
    result = svc.check_duty_legality(
        framework=FTLFramework.FAA_117,
        proposed_fdp_start=utc("2026-05-16T06:00:00"),
        proposed_fdp_end=utc("2026-05-16T12:00:00"),
        flight_time_in_fdp_hours=5.0,
        flight_time_last_28days=97.0,   # 97+5=102 > 100h
    )
    assert result.legal is False
    assert any("28-day" in v for v in result.violations)


def test_easa_ftl_legal_assignment():
    result = svc.check_duty_legality(
        framework=FTLFramework.EASA_FTL,
        proposed_fdp_start=utc("2026-05-16T07:00:00"),
        proposed_fdp_end=utc("2026-05-16T18:00:00"),   # 11h FDP < 13h EASA max
        flight_time_in_fdp_hours=9.0,
        flight_time_last_28days=60.0,
        flight_time_last_365days=700.0,
    )
    assert result.legal is True


def test_easa_annual_limit_exceeded():
    result = svc.check_duty_legality(
        framework=FTLFramework.EASA_FTL,
        proposed_fdp_start=utc("2026-05-16T07:00:00"),
        proposed_fdp_end=utc("2026-05-16T14:00:00"),
        flight_time_in_fdp_hours=6.0,
        flight_time_last_365days=896.0,   # 896+6=902 > 900h
    )
    assert result.legal is False
    assert any("Annual" in v for v in result.violations)


def test_faa_91_advisory_only():
    result = svc.check_duty_legality(
        framework=FTLFramework.FAA_91,
        proposed_fdp_start=utc("2026-05-16T00:00:00"),
        proposed_fdp_end=utc("2026-05-16T20:00:00"),
        flight_time_in_fdp_hours=18.0,
    )
    assert result.legal is True   # No statutory limits under Part 91
    assert result.violations == []
    assert any("advisory" in w.lower() for w in result.warnings)
