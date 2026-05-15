"""
Eurocontrol Network Manager B2B (Business to Business) adapter.

Access requires a signed NM B2B Agreement and PKI certificate from Eurocontrol.
Apply at: https://www.eurocontrol.int/service/network-manager-business-business-b2b-web-services

B2B provides:
  - IFPS flight plan filing and retrieval for European airspace (ECAC)
  - ATFM (Air Traffic Flow Management) slots and regulations
  - NOTAM retrieval for European airspace
  - Trajectory data (4D trajectory prediction)

Protocol: SOAP/XML over HTTPS with mutual TLS (client certificate required).
WSDL: https://www.nm.eurocontrol.int/B2B_HELP/wsdl/latest/

Environment:
  - OPS (production):  https://www.nm.eurocontrol.int/B2B_OPS/
  - PREOPS (staging):  https://www.nm.eurocontrol.int/B2B_PREOPS/
  - OPS-PROXY:         https://www.nm.eurocontrol.int/B2B_PROXY/ (for testing without live data)

NOTE: This module requires zeep (SOAP) and a valid NM B2B PKI certificate.
      Without a certificate, calls will fail with TLS handshake errors.
      Obtain certificate by completing the NM B2B agreement with Eurocontrol.
"""

from dataclasses import dataclass
from datetime import datetime, date
from pathlib import Path
from app.config import settings

# zeep is only imported when actually instantiating the client, to avoid
# hard import failures in environments without the certificate configured.


@dataclass
class ATFMSlot:
    """ATFCM departure slot assigned by Eurocontrol Network Manager."""
    flight_id: str
    ctot: datetime          # Calculated Take-Off Time
    regulation_id: str | None
    regulation_reason: str | None
    most_penalising_regulation: str | None


@dataclass
class EurocontrolFlightPlan:
    """Flight plan record from Eurocontrol IFPS."""
    ifps_id: str            # Eurocontrol IFPS identifier (e.g. AA12345678)
    state: str              # FILED, ACCEPTED, MODIFIED, SUSPENDED, CLOSED
    aircraft_id: str        # Call sign / aircraft identification
    departure_icao: str
    arrival_icao: str
    eobt: datetime | None   # Estimated Off-Block Time
    total_eet: str | None   # Total estimated elapsed time (HHMM)
    route: str | None
    requested_level: str | None
    equipment: str | None   # ICAO equipment suffix
    surveillance: str | None


@dataclass
class EurocontrolNotam:
    notam_id: str
    type: str               # NOTAM, SNOWTAM, ASHTAM, etc.
    series: str | None
    number: str | None
    year: int | None
    effective_from: datetime | None
    effective_to: datetime | None
    schedule: str | None
    raw_text: str | None
    affected_fir: str | None


class EurocontrolB2BClientError(Exception):
    """Raised for configuration or connectivity issues with Eurocontrol B2B."""


class EurocontrolB2BClient:
    """
    SOAP client for Eurocontrol Network Manager B2B web services.

    Prerequisites:
      1. Signed NM B2B agreement with Eurocontrol
      2. PKI certificate (PKCS#12 .p12 or PEM format) configured in settings:
           eurocontrol_b2b_cert_path
           eurocontrol_b2b_cert_password
      3. IP address whitelisted with Eurocontrol (required for OPS environment)

    Without a valid certificate, this client will raise EurocontrolB2BClientError
    on instantiation to fail fast rather than at request time.
    """

    def __init__(self) -> None:
        self._wsdl = settings.eurocontrol_b2b_wsdl
        self._cert_path = settings.eurocontrol_b2b_cert_path
        self._cert_password = settings.eurocontrol_b2b_cert_password
        self._client = None   # Lazy-loaded zeep client

    def _ensure_client(self) -> None:
        """Initialize zeep SOAP client with PKI certificate."""
        if self._client is not None:
            return

        if not self._cert_path or not Path(self._cert_path).exists():
            raise EurocontrolB2BClientError(
                "Eurocontrol B2B PKI certificate not configured. "
                "Set eurocontrol_b2b_cert_path in settings and ensure the certificate file exists. "
                "Certificate obtained by signing the NM B2B agreement at "
                "https://www.eurocontrol.int/service/network-manager-business-business-b2b-web-services"
            )

        try:
            import zeep
            from zeep.transports import Transport
            import requests
            from requests_pkcs12 import Pkcs12Adapter

            session = requests.Session()
            session.mount(
                "https://",
                Pkcs12Adapter(
                    pkcs12_filename=self._cert_path,
                    pkcs12_password=self._cert_password,
                ),
            )
            transport = Transport(session=session, timeout=60)
            self._client = zeep.Client(wsdl=self._wsdl, transport=transport)
        except ImportError as e:
            raise EurocontrolB2BClientError(
                f"Missing dependency for Eurocontrol B2B: {e}. "
                "Install: pip install zeep requests-pkcs12"
            ) from e

    # ── Flight Plan Filing ────────────────────────────────────────────────────

    async def file_flight_plan(
        self,
        aircraft_id: str,
        aircraft_type: str,
        departure_icao: str,
        arrival_icao: str,
        eobt: datetime,
        route: str,
        requested_level: str,
        total_eet_hhmm: str,
        equipment: str = "SDFGHIRWXY",
        surveillance: str = "SDE1E2",
        wake_turbulence: str = "M",
    ) -> EurocontrolFlightPlan:
        """
        File an IFR flight plan with Eurocontrol IFPS.

        Args:
            aircraft_id: ICAO aircraft identification (call sign), max 7 chars
            aircraft_type: ICAO aircraft type designator (e.g. "B738")
            departure_icao: Departure airport ICAO code
            arrival_icao: Destination airport ICAO code
            eobt: Estimated Off-Block Time (UTC)
            route: ICAO route string (e.g. "DCT KONAN UL607 SORIX")
            requested_level: Requested cruising level (e.g. "F350" or "A080")
            total_eet_hhmm: Total estimated elapsed time in HHMM (e.g. "0430")
            equipment: ICAO equipment codes (COM/NAV)
            surveillance: ICAO surveillance codes (ADS-B, Mode S, etc.)
            wake_turbulence: L/M/H/J per ICAO field 9

        Returns:
            EurocontrolFlightPlan with IFPS ID and initial state.
        """
        self._ensure_client()

        # Build the B2B FlightPlanMessageRequest
        request = {
            "flightPlanData": {
                "aircraftId": aircraft_id,
                "aircraftType": {
                    "icaoId": aircraft_type,
                    "wakeTurbulence": wake_turbulence,
                },
                "departure": {
                    "icaoId": departure_icao,
                    "eobt": eobt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
                "destination": {
                    "icaoId": arrival_icao,
                    "totalEet": total_eet_hhmm,
                },
                "requestedFlightLevels": [{"flightLevel": requested_level}],
                "route": route,
                "flightPurpose": "OTHER",
                "equipment": {"com": equipment, "surveillance": surveillance},
            }
        }

        response = self._client.service.fileFlightPlan(**request)
        return self._parse_flight_plan(response)

    async def get_flight_plan(self, ifps_id: str) -> EurocontrolFlightPlan | None:
        """Retrieve a filed flight plan by its Eurocontrol IFPS ID."""
        self._ensure_client()
        response = self._client.service.retrieveFlightPlan(ifpsId=ifps_id)
        if response is None:
            return None
        return self._parse_flight_plan(response)

    async def get_atfm_slot(self, ifps_id: str) -> ATFMSlot | None:
        """
        Retrieve the ATFCM departure slot (CTOT) for a flight.

        Returns None if no slot has been assigned (flight is not regulated).
        """
        self._ensure_client()
        response = self._client.service.retrieveFlightPlanAndFlightStatus(ifpsId=ifps_id)
        if response is None:
            return None

        slot_data = getattr(response, "ctot", None)
        if not slot_data:
            return None

        return ATFMSlot(
            flight_id=ifps_id,
            ctot=slot_data,
            regulation_id=getattr(response, "mostPenalisingRegulationId", None),
            regulation_reason=getattr(response, "regulationCause", None),
            most_penalising_regulation=getattr(response, "mostPenalisingRegulation", None),
        )

    # ── NOTAM Retrieval ───────────────────────────────────────────────────────

    async def get_notams_for_area(
        self,
        fir_codes: list[str],
        effective_from: datetime,
        effective_to: datetime,
    ) -> list[EurocontrolNotam]:
        """
        Retrieve NOTAMs for a list of ICAO FIR codes within a time window.

        Args:
            fir_codes: List of ICAO FIR identifiers (e.g. ["EGTT", "LFBB", "EDGG"])
            effective_from: Start of validity window (UTC)
            effective_to: End of validity window (UTC)
        """
        self._ensure_client()

        request = {
            "firList": fir_codes,
            "validFrom": effective_from.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "validTo": effective_to.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        response = self._client.service.retrieveNotamList(**request)
        notams = []
        for item in (response or []):
            notams.append(
                EurocontrolNotam(
                    notam_id=getattr(item, "notamId", ""),
                    type=getattr(item, "type", ""),
                    series=getattr(item, "series", None),
                    number=getattr(item, "number", None),
                    year=getattr(item, "year", None),
                    effective_from=getattr(item, "effectiveFrom", None),
                    effective_to=getattr(item, "effectiveTo", None),
                    schedule=getattr(item, "schedule", None),
                    raw_text=getattr(item, "rawText", None),
                    affected_fir=getattr(item, "affectedFIR", None),
                )
            )
        return notams

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _parse_flight_plan(self, response: object) -> EurocontrolFlightPlan:
        return EurocontrolFlightPlan(
            ifps_id=getattr(response, "ifpsId", ""),
            state=getattr(response, "flightPlanState", ""),
            aircraft_id=getattr(response, "aircraftId", ""),
            departure_icao=getattr(
                getattr(response, "departure", None), "icaoId", ""
            ),
            arrival_icao=getattr(
                getattr(response, "destination", None), "icaoId", ""
            ),
            eobt=getattr(
                getattr(response, "departure", None), "eobt", None
            ),
            total_eet=getattr(
                getattr(response, "destination", None), "totalEet", None
            ),
            route=getattr(response, "route", None),
            requested_level=None,
            equipment=None,
            surveillance=None,
        )
