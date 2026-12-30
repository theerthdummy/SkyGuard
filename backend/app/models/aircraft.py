"""Pydantic models for SkyGuard Phase 1B Aircraft State Engine.

Separates static illustrative performance specifications from live/simulated
aircraft state and enforces strict REAL vs SIMULATED source provenance.
"""

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class AircraftSource(str, Enum):
    REAL = "REAL"
    SIMULATED = "SIMULATED"


class FlightPhase(str, Enum):
    PREFLIGHT = "PREFLIGHT"
    TAXI_OUT = "TAXI_OUT"
    TAKEOFF = "TAKEOFF"
    CLIMB = "CLIMB"
    CRUISE = "CRUISE"
    DESCENT = "DESCENT"
    APPROACH = "APPROACH"
    LANDING = "LANDING"
    TAXI_IN = "TAXI_IN"
    ARRIVED = "ARRIVED"
    DIVERTING = "DIVERTING"
    UNKNOWN = "UNKNOWN"


class FlightStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    DIVERTED = "DIVERTED"
    LANDED = "LANDED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"


class AircraftIdentity(BaseModel):
    aircraft_id: str = Field(..., min_length=1, max_length=64)
    icao24: str = Field(..., min_length=1, max_length=16)
    callsign: str | None = Field(default=None, max_length=16)
    registration: str | None = Field(default=None, max_length=24)
    aircraft_type: str | None = Field(default=None, max_length=32)
    operator: str | None = Field(default=None, max_length=64)


class AircraftPosition(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    altitude_ft: float | None = Field(
        default=None,
        ge=-1500.0,
        le=60000.0,
        description="Feet MSL (allows below-sea-level airports such as LLMV/LLSD).",
    )
    groundspeed_kts: float | None = Field(default=None, ge=0.0, le=1200.0)
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    vertical_rate_fpm: float | None = Field(default=None, ge=-15000.0, le=15000.0)


class AircraftFuel(BaseModel):
    fuel_capacity_kg: float | None = Field(default=None, gt=0.0)
    fuel_remaining_kg: float | None = Field(default=None, ge=0.0)
    fuel_flow_kg_per_hour: float | None = Field(default=None, ge=0.0)

    @model_validator(mode="after")
    def validate_fuel_within_capacity(self) -> "AircraftFuel":
        if (
            self.fuel_capacity_kg is not None
            and self.fuel_remaining_kg is not None
            and self.fuel_remaining_kg > self.fuel_capacity_kg
        ):
            raise ValueError("fuel_remaining_kg cannot exceed fuel_capacity_kg.")
        return self


class AircraftFlight(BaseModel):
    origin_icao: str | None = Field(default=None, min_length=3, max_length=8)
    destination_icao: str | None = Field(default=None, min_length=3, max_length=8)
    flight_phase: FlightPhase = FlightPhase.UNKNOWN
    flight_status: FlightStatus = FlightStatus.UNKNOWN


class AircraftPerformanceSpec(BaseModel):
    """Static aircraft performance envelope kept separate from live state."""

    aircraft_type: str
    max_operating_altitude_ft: float = Field(..., gt=0)
    max_speed_kts: float = Field(..., gt=0)
    typical_cruise_speed_kts: float = Field(..., gt=0)
    fuel_capacity_kg: float = Field(..., gt=0)
    typical_cruise_fuel_flow_kg_per_hour: float = Field(..., gt=0)
    max_takeoff_weight_kg: float | None = Field(default=None, gt=0)
    max_landing_weight_kg: float | None = Field(default=None, gt=0)
    is_illustrative: bool = True
    notes: str | None = None


class AircraftState(BaseModel):
    identity: AircraftIdentity
    position: AircraftPosition = Field(default_factory=AircraftPosition)
    fuel: AircraftFuel = Field(default_factory=AircraftFuel)
    flight: AircraftFlight = Field(default_factory=AircraftFlight)
    source: AircraftSource
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    simulation_id: str | None = None
    performance_spec: AircraftPerformanceSpec | None = None


class CreateSimulatedAircraftRequest(BaseModel):
    identity: AircraftIdentity
    position: AircraftPosition = Field(default_factory=AircraftPosition)
    fuel: AircraftFuel = Field(default_factory=AircraftFuel)
    flight: AircraftFlight = Field(default_factory=AircraftFlight)
    simulation_id: str | None = Field(default="default")
    timestamp: datetime | None = None


class UpdateAircraftStateRequest(BaseModel):
    position: AircraftPosition | None = None
    fuel: AircraftFuel | None = None
    flight: AircraftFlight | None = None
    timestamp: datetime | None = None


class AircraftListResponse(BaseModel):
    items: list[AircraftState] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50
    source_filter: AircraftSource | None = None
    status_filter: FlightStatus | None = None
