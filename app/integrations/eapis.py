"""
CBP eAPIS (Electronic Advance Passenger Information System) adapter.

Required by 19 CFR 122.49a for all general aviation international arrivals to the US.
Manifests must be submitted at least 60 minutes before departure for flights < 6 hours,
or at least 60 minutes before entering US airspace for longer flights.

CBP eAPIS portal: https://eapis.cbp.dhs.gov/
XML schema documentation: https://eapis.cbp.dhs.gov/help/

This adapter builds the required XML manifest and submits it via HTTPS POST.
Use eapis_test_mode=True in settings to target the test endpoint during development.
"""

from datetime import datetime, timezone
from lxml import etree
import httpx
from app.config import settings
from app.models.flight import Flight, Passenger
from app.models.crew import CrewMember, FlightCrewAssignment


# CBP schema namespace
_EAPIS_NS = "http://www.cbp.dhs.gov/XMLSchema/eAPIS/1"

_TEST_ENDPOINT = "https://eapis.cbp.dhs.gov/api/submit/test"
_PROD_ENDPOINT = "https://eapis.cbp.dhs.gov/api/submit"


class EAPISManifestError(Exception):
    pass


class EAPISClient:
    """
    Builds and submits CBP eAPIS XML manifests for general aviation international flights.

    Flight types covered:
      - Inbound (arriving in US from international origin)
      - Outbound (departing US to international destination) — US citizens only required
    """

    def __init__(self) -> None:
        self._endpoint = _TEST_ENDPOINT if settings.eapis_test_mode else _PROD_ENDPOINT

    def build_manifest_xml(
        self,
        flight: Flight,
        passengers: list[Passenger],
        crew_assignments: list[FlightCrewAssignment],
        direction: str = "A",  # A=Arrival, D=Departure
    ) -> bytes:
        """
        Build a CBP eAPIS XML manifest.

        Args:
            flight: The flight record (departure/arrival ICAO, times, aircraft registration)
            passengers: Passenger list with passport data
            crew_assignments: Crew assignments with crew member passport/license data
            direction: "A" for arrival into US, "D" for departure from US

        Returns:
            UTF-8 encoded XML bytes ready for submission.

        Raises:
            EAPISManifestError: If required fields are missing.
        """
        self._validate_flight(flight)

        root = etree.Element("eAPIS", nsmap={None: _EAPIS_NS})
        root.set("schemaVersion", "3.0")

        # ── Flight segment ────────────────────────────────────────────────────
        flight_elem = etree.SubElement(root, "flight")
        _txt(flight_elem, "flightType", "GA")  # General Aviation
        _txt(flight_elem, "direction", direction)
        _txt(flight_elem, "tailNumber", flight.aircraft.registration if flight.aircraft else "")
        _txt(flight_elem, "aircraftTypeCode", flight.aircraft.type_code if flight.aircraft else "")

        departure = etree.SubElement(flight_elem, "departure")
        _txt(departure, "airportCode", flight.departure_icao)
        _txt(departure, "scheduledDepartureDateTime", _fmt_dt(flight.scheduled_departure))

        arrival = etree.SubElement(flight_elem, "arrival")
        _txt(arrival, "airportCode", flight.arrival_icao)
        _txt(arrival, "scheduledArrivalDateTime", _fmt_dt(flight.scheduled_arrival))

        # ── Crew members ──────────────────────────────────────────────────────
        crew_list = etree.SubElement(root, "crewList")
        for assignment in crew_assignments:
            cm = assignment.crew_member
            if cm is None:
                continue
            self._append_person(crew_list, "crewMember", cm, is_crew=True)

        # ── Passengers ───────────────────────────────────────────────────────
        pax_list = etree.SubElement(root, "passengerList")
        for pax in passengers:
            self._append_passenger(pax_list, pax)

        # ── Submitting carrier info ───────────────────────────────────────────
        carrier = etree.SubElement(root, "transmitter")
        _txt(carrier, "username", settings.eapis_username)

        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)

    def _append_person(
        self, parent: etree._Element, tag: str, crew: CrewMember, is_crew: bool
    ) -> None:
        elem = etree.SubElement(parent, tag)
        _txt(elem, "lastName", crew.last_name)
        _txt(elem, "firstName", crew.first_name)
        if crew.date_of_birth:
            _txt(elem, "dateOfBirth", crew.date_of_birth.strftime("%Y-%m-%d"))
        if crew.nationality:
            _txt(elem, "nationality", crew.nationality)
        if crew.passport_number:
            doc = etree.SubElement(elem, "travelDocument")
            _txt(doc, "documentType", "P")  # Passport
            _txt(doc, "documentNumber", crew.passport_number)
            if crew.passport_country:
                _txt(doc, "issuingCountry", crew.passport_country)
            if crew.passport_expiry:
                _txt(doc, "expirationDate", crew.passport_expiry.strftime("%Y-%m-%d"))

    def _append_passenger(self, parent: etree._Element, pax: Passenger) -> None:
        elem = etree.SubElement(parent, "passenger")
        _txt(elem, "lastName", pax.last_name)
        _txt(elem, "firstName", pax.first_name)
        if pax.date_of_birth:
            dob = pax.date_of_birth
            if hasattr(dob, "strftime"):
                _txt(elem, "dateOfBirth", dob.strftime("%Y-%m-%d"))
        if pax.nationality:
            _txt(elem, "nationality", pax.nationality)
        if pax.passport_number:
            doc = etree.SubElement(elem, "travelDocument")
            _txt(doc, "documentType", "P")
            _txt(doc, "documentNumber", pax.passport_number)
            if pax.passport_country:
                _txt(doc, "issuingCountry", pax.passport_country)
            if pax.passport_expiry:
                _txt(doc, "expirationDate", pax.passport_expiry.strftime("%Y-%m-%d"))

    def _validate_flight(self, flight: Flight) -> None:
        errors = []
        if not flight.departure_icao:
            errors.append("departure_icao is required")
        if not flight.arrival_icao:
            errors.append("arrival_icao is required")
        if not flight.scheduled_departure:
            errors.append("scheduled_departure is required")
        if not flight.scheduled_arrival:
            errors.append("scheduled_arrival is required")
        if not flight.aircraft:
            errors.append("aircraft with registration is required")
        if errors:
            raise EAPISManifestError(f"eAPIS validation failed: {'; '.join(errors)}")

    async def submit_manifest(
        self,
        manifest_xml: bytes,
    ) -> dict:
        """
        Submit manifest XML to CBP eAPIS endpoint.

        Returns response dict with keys: success, submission_id, message, raw_response.
        """
        auth = (settings.eapis_username, settings.eapis_password)
        headers = {"Content-Type": "application/xml", "Accept": "application/xml"}

        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                self._endpoint,
                content=manifest_xml,
                headers=headers,
                auth=auth,
            )

        if resp.status_code == 200:
            # Parse CBP response to extract submission_id
            try:
                root = etree.fromstring(resp.content)
                submission_id = root.findtext("submissionId") or ""
                message = root.findtext("message") or "Accepted"
            except etree.XMLSyntaxError:
                submission_id = ""
                message = resp.text

            return {
                "success": True,
                "submission_id": submission_id,
                "message": message,
                "raw_response": resp.text,
            }
        else:
            return {
                "success": False,
                "submission_id": None,
                "message": f"HTTP {resp.status_code}: {resp.text[:512]}",
                "raw_response": resp.text,
            }


def _txt(parent: etree._Element, tag: str, text: str) -> etree._Element:
    elem = etree.SubElement(parent, tag)
    elem.text = text
    return elem


def _fmt_dt(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
