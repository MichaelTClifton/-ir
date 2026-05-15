from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    database_url: str = "postgresql+asyncpg://ir:ir@localhost:5432/ir"

    # Redis (task queue / caching)
    redis_url: str = "redis://localhost:6379/0"

    # ── Tier 1: Free / No-contract APIs ──────────────────────────────────────
    # NOAA Aviation Weather Center — no auth required
    awc_base_url: str = "https://aviationweather.gov/api/data"

    # FAA NOTAM API — free, API key required (register at api.faa.gov)
    faa_notam_api_key: str = ""
    faa_notam_base_url: str = "https://external-api.faa.gov/notamapi/v1/notams"

    # OurAirports — public CSV downloads
    ourairports_base_url: str = "https://ourairports.com/data"

    # ── Tier 2: Paid APIs ─────────────────────────────────────────────────────
    # FlightAware AeroAPI
    flightaware_api_key: str = ""
    flightaware_base_url: str = "https://aeroapi.flightaware.com/aeroapi"

    # OpenSky Network (fallback tracker)
    opensky_username: str = ""
    opensky_password: str = ""
    opensky_base_url: str = "https://opensky-network.org/api"

    # Spire Aviation (satellite ADS-B — oceanic coverage)
    spire_api_key: str = ""
    spire_base_url: str = "https://api.spire.com/aviation"

    # ── Tier 3: Enterprise / Agreement-Required ───────────────────────────────
    # Eurocontrol B2B — requires signed NM B2B agreement + PKI certificate
    eurocontrol_b2b_wsdl: str = "https://www.nm.eurocontrol.int/B2B_HELP/wsdl/latest/"
    eurocontrol_b2b_cert_path: str = ""   # path to .p12 / .pem client cert
    eurocontrol_b2b_cert_password: str = ""

    # CBP eAPIS — free with CBP operator account; use test endpoint during dev
    eapis_endpoint: str = "https://eapis.cbp.dhs.gov/api/swagger"
    eapis_username: str = ""
    eapis_password: str = ""
    eapis_test_mode: bool = True

    # Universal Weather & Aviation (trip support, permits)
    universal_wx_api_key: str = ""
    universal_wx_base_url: str = ""

    # Jeppesen NavData (AIRAC — SFTP/FTP credentials)
    jeppesen_ftp_host: str = ""
    jeppesen_ftp_user: str = ""
    jeppesen_ftp_password: str = ""

    # World Fuel / JAMCO (fuel ordering)
    world_fuel_api_key: str = ""
    world_fuel_base_url: str = ""

    # ── Crew Enrichment APIs ──────────────────────────────────────────────────
    # Foursquare (crew layover activity recommendations)
    foursquare_api_key: str = ""
    foursquare_base_url: str = "https://api.foursquare.com/v3"

    # Mapbox (route visualization)
    mapbox_access_token: str = ""


settings = Settings()
