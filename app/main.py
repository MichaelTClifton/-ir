from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.weather.router import router as weather_router
from app.api.notams.router import router as notams_router
from app.api.flights.router import router as flights_router

app = FastAPI(
    title="IR Flight Operations",
    description=(
        "Charter and ferry flight dispatch, catering, and crew logistics platform. "
        "Integrates with FAA, Eurocontrol, CBP eAPIS, FlightAware, and NOAA AWC."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(weather_router, prefix="/api/v1")
app.include_router(notams_router, prefix="/api/v1")
app.include_router(flights_router, prefix="/api/v1")


@app.get("/health", tags=["system"])
async def health() -> dict:
    return {"status": "ok", "version": app.version}
