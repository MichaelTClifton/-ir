from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.flight import Flight, FlightType, FlightStatus

router = APIRouter(prefix="/flights", tags=["flights"])


class FlightCreate(BaseModel):
    flight_number: str | None = None
    flight_type: FlightType
    aircraft_id: int
    departure_icao: str
    arrival_icao: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    route_string: str | None = None
    alternate_icao: str | None = None
    alternate2_icao: str | None = None
    requested_altitude: int | None = None


class FlightResponse(BaseModel):
    id: int
    flight_number: str | None
    flight_type: FlightType
    status: FlightStatus
    aircraft_id: int
    departure_icao: str
    arrival_icao: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    route_string: str | None
    alternate_icao: str | None
    distance_nm: float | None

    model_config = {"from_attributes": True}


@router.post("/", response_model=FlightResponse, status_code=201, summary="Create a new flight")
async def create_flight(payload: FlightCreate, db: AsyncSession = Depends(get_db)) -> FlightResponse:
    flight = Flight(**payload.model_dump())
    db.add(flight)
    await db.commit()
    await db.refresh(flight)
    return FlightResponse.model_validate(flight)


@router.get("/", response_model=list[FlightResponse], summary="List flights")
async def list_flights(
    status: FlightStatus | None = Query(default=None),
    flight_type: FlightType | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0),
    db: AsyncSession = Depends(get_db),
) -> list[FlightResponse]:
    q = select(Flight)
    if status:
        q = q.where(Flight.status == status)
    if flight_type:
        q = q.where(Flight.flight_type == flight_type)
    q = q.limit(limit).offset(offset).order_by(Flight.scheduled_departure)
    result = await db.execute(q)
    return [FlightResponse.model_validate(f) for f in result.scalars()]


@router.get("/{flight_id}", response_model=FlightResponse, summary="Get flight by ID")
async def get_flight(flight_id: int, db: AsyncSession = Depends(get_db)) -> FlightResponse:
    result = await db.execute(select(Flight).where(Flight.id == flight_id))
    flight = result.scalar_one_or_none()
    if not flight:
        raise HTTPException(status_code=404, detail="Flight not found")
    return FlightResponse.model_validate(flight)


@router.patch("/{flight_id}/status", response_model=FlightResponse, summary="Update flight status")
async def update_flight_status(
    flight_id: int,
    status: FlightStatus,
    db: AsyncSession = Depends(get_db),
) -> FlightResponse:
    result = await db.execute(select(Flight).where(Flight.id == flight_id))
    flight = result.scalar_one_or_none()
    if not flight:
        raise HTTPException(status_code=404, detail="Flight not found")
    flight.status = status
    await db.commit()
    await db.refresh(flight)
    return FlightResponse.model_validate(flight)
