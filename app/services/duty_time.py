"""
Flight and duty time compliance service.

Implements limits from:
  - FAA Part 117 (US air carrier / Part 135 with 117 operations specs)
  - EASA ORO.FTL.205 (European air operator FTL scheme)

For ferry operations under Part 91, the FAA does not impose statutory FTL limits,
but operators typically apply Part 117 or their own Part 91.1059 limits voluntarily.

This service calculates whether a proposed duty assignment is legal given
a crew member's recent duty history.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum


class FTLFramework(str, Enum):
    FAA_117 = "FAA_117"
    EASA_FTL = "EASA_FTL"
    FAA_91 = "FAA_91"        # No statutory limit, advisory only


@dataclass
class DutyCheckResult:
    legal: bool
    framework: FTLFramework
    violations: list[str]
    warnings: list[str]
    fdp_available_hours: float | None    # Remaining FDP today
    rest_required_hours: float | None    # Minimum rest before next duty


# ── FAA Part 117 Limits ──────────────────────────────────────────────────────
# Table B: Max FDP based on ACCLIMATION and scheduled flight segments
# Simplified: single segment, 2-crew, well-rested scenario
_FAA_117_MAX_FDP_HOURS = 9.0           # Conservative baseline (varies by segments & augmented)
_FAA_117_MAX_FLIGHT_TIME_24H = 8.0
_FAA_117_MAX_FLIGHT_TIME_28DAY = 100.0
_FAA_117_MAX_FLIGHT_TIME_365DAY = 1000.0
_FAA_117_MIN_REST_HOURS = 10.0

# ── EASA ORO.FTL Limits ───────────────────────────────────────────────────────
_EASA_MAX_FDP_HOURS = 13.0             # Basic FDP limit (varies by RP, sectors, acclimatisation)
_EASA_MAX_FT_28DAY = 100.0
_EASA_MAX_FT_YEAR = 900.0
_EASA_MIN_REST_HOURS = 12.0            # ORO.FTL.235 minimum rest


class DutyTimeService:
    """
    Evaluate FTL compliance for a proposed crew duty period.

    Designed to be called before dispatch release to surface any legal violations
    or warnings. Does not modify any records — call persist_duty_record separately.
    """

    def check_duty_legality(
        self,
        framework: FTLFramework,
        proposed_fdp_start: datetime,
        proposed_fdp_end: datetime,
        flight_time_in_fdp_hours: float,
        # Rolling accumulators (from DutyTimeRecord)
        flight_time_last_24h: float = 0.0,
        flight_time_last_28days: float = 0.0,
        flight_time_last_365days: float = 0.0,
        last_rest_start: datetime | None = None,
        last_rest_end: datetime | None = None,
    ) -> DutyCheckResult:
        """
        Check whether a proposed FDP is legal under the specified framework.

        All datetimes should be timezone-aware (UTC).
        """
        violations: list[str] = []
        warnings: list[str] = []

        fdp_hours = (proposed_fdp_end - proposed_fdp_start).total_seconds() / 3600

        if framework == FTLFramework.FAA_117:
            self._check_faa_117(
                fdp_hours,
                flight_time_in_fdp_hours,
                flight_time_last_24h,
                flight_time_last_28days,
                flight_time_last_365days,
                last_rest_start,
                last_rest_end,
                proposed_fdp_start,
                violations,
                warnings,
            )
            min_rest = _FAA_117_MIN_REST_HOURS
            fdp_available = max(0.0, _FAA_117_MAX_FDP_HOURS - fdp_hours)

        elif framework == FTLFramework.EASA_FTL:
            self._check_easa_ftl(
                fdp_hours,
                flight_time_in_fdp_hours,
                flight_time_last_28days,
                flight_time_last_365days,
                last_rest_start,
                last_rest_end,
                proposed_fdp_start,
                violations,
                warnings,
            )
            min_rest = _EASA_MIN_REST_HOURS
            fdp_available = max(0.0, _EASA_MAX_FDP_HOURS - fdp_hours)

        else:  # FAA_91 — advisory only
            warnings.append(
                "FAA Part 91 operations: no statutory FTL limits apply. "
                "Operator advisory limits should be monitored."
            )
            min_rest = 8.0
            fdp_available = None

        return DutyCheckResult(
            legal=len(violations) == 0,
            framework=framework,
            violations=violations,
            warnings=warnings,
            fdp_available_hours=fdp_available,
            rest_required_hours=min_rest,
        )

    def _check_faa_117(
        self,
        fdp_hours: float,
        ft_hours: float,
        ft_24h: float,
        ft_28d: float,
        ft_365d: float,
        last_rest_start: datetime | None,
        last_rest_end: datetime | None,
        fdp_start: datetime,
        violations: list[str],
        warnings: list[str],
    ) -> None:
        if fdp_hours > _FAA_117_MAX_FDP_HOURS:
            violations.append(
                f"FAA 117: FDP {fdp_hours:.1f}h exceeds max {_FAA_117_MAX_FDP_HOURS}h "
                "(single-segment, unaugmented baseline)"
            )

        if ft_hours + ft_24h > _FAA_117_MAX_FLIGHT_TIME_24H:
            violations.append(
                f"FAA 117.65(a): Flight time in 24h window ({ft_hours + ft_24h:.1f}h) "
                f"exceeds {_FAA_117_MAX_FLIGHT_TIME_24H}h limit"
            )

        if ft_28d + ft_hours > _FAA_117_MAX_FLIGHT_TIME_28DAY:
            violations.append(
                f"FAA 117.65(b): 28-day flight time ({ft_28d + ft_hours:.1f}h) "
                f"exceeds {_FAA_117_MAX_FLIGHT_TIME_28DAY}h limit"
            )

        if ft_365d + ft_hours > _FAA_117_MAX_FLIGHT_TIME_365DAY:
            violations.append(
                f"FAA 117.65(c): 365-day flight time ({ft_365d + ft_hours:.1f}h) "
                f"exceeds {_FAA_117_MAX_FLIGHT_TIME_365DAY}h limit"
            )

        if last_rest_end:
            rest_before_fdp = (fdp_start - last_rest_end).total_seconds() / 3600
            if rest_before_fdp > 0:
                pass  # crew still in rest — ok
        if last_rest_start and last_rest_end:
            actual_rest = (last_rest_end - last_rest_start).total_seconds() / 3600
            if actual_rest < _FAA_117_MIN_REST_HOURS:
                violations.append(
                    f"FAA 117.25: Rest period ({actual_rest:.1f}h) below "
                    f"minimum {_FAA_117_MIN_REST_HOURS}h"
                )

        if fdp_hours > _FAA_117_MAX_FDP_HOURS * 0.9:
            warnings.append(
                f"FDP is at {fdp_hours / _FAA_117_MAX_FDP_HOURS * 100:.0f}% of maximum"
            )

    def _check_easa_ftl(
        self,
        fdp_hours: float,
        ft_hours: float,
        ft_28d: float,
        ft_365d: float,
        last_rest_start: datetime | None,
        last_rest_end: datetime | None,
        fdp_start: datetime,
        violations: list[str],
        warnings: list[str],
    ) -> None:
        if fdp_hours > _EASA_MAX_FDP_HOURS:
            violations.append(
                f"EASA ORO.FTL.205: FDP {fdp_hours:.1f}h exceeds basic max {_EASA_MAX_FDP_HOURS}h"
            )

        if ft_28d + ft_hours > _EASA_MAX_FT_28DAY:
            violations.append(
                f"EASA ORO.FTL.210: 28-day FT ({ft_28d + ft_hours:.1f}h) "
                f"exceeds {_EASA_MAX_FT_28DAY}h"
            )

        if ft_365d + ft_hours > _EASA_MAX_FT_YEAR:
            violations.append(
                f"EASA ORO.FTL.210: Annual FT ({ft_365d + ft_hours:.1f}h) "
                f"exceeds {_EASA_MAX_FT_YEAR}h"
            )

        if last_rest_start and last_rest_end:
            actual_rest = (last_rest_end - last_rest_start).total_seconds() / 3600
            if actual_rest < _EASA_MIN_REST_HOURS:
                violations.append(
                    f"EASA ORO.FTL.235: Rest period ({actual_rest:.1f}h) below "
                    f"minimum {_EASA_MIN_REST_HOURS}h"
                )

        if fdp_hours > _EASA_MAX_FDP_HOURS * 0.85:
            warnings.append(
                f"FDP is at {fdp_hours / _EASA_MAX_FDP_HOURS * 100:.0f}% of EASA maximum"
            )

    def minimum_rest_after_fdp(
        self,
        framework: FTLFramework,
        fdp_hours: float,
    ) -> float:
        """Return minimum required rest period (hours) following an FDP of given length."""
        if framework == FTLFramework.FAA_117:
            # Part 117.25(b): rest >= FDP if FDP > 10h (simplified)
            return max(_FAA_117_MIN_REST_HOURS, fdp_hours if fdp_hours > 10 else 10.0)
        elif framework == FTLFramework.EASA_FTL:
            return max(_EASA_MIN_REST_HOURS, fdp_hours)
        return 8.0
