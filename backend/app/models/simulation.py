"""Pydantic models for Phase 1E deterministic flight simulation engine."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SimFlightPhase(str, Enum):
    PARKED = "PARKED"
    TAXI = "TAXI"
    TAKEOFF = "TAKEOFF"
    CLIMB = "CLIMB"
    CRUISE = "CRUISE"
    DESCENT = "DESCENT"
    APPROACH = "APPROACH"
    LANDING = "LANDING"
    ARRIVED = "ARRIVED"


class SimulationStatus(str, Enum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    COMPLETED = "COMPLETED"
    FUEL_EXHAUSTED = "FUEL_EXHAUSTED"
    ERROR = "ERROR"


class EventSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class SimulationEvent(BaseModel):
    event_id: str
    simulation_id: str
    aircraft_id: str | None = None
    event_type: str
    severity: EventSeverity = EventSeverity.INFO
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    metadata: dict[str, Any] = Field(default_factory=dict)


class SimulationAircraftConfig(BaseModel):
    aircraft_id: str = Field(..., min_length=1, max_length=64)
    callsign: str = Field(..., min_length=1, max_length=16)
    origin_icao: str = Field(..., min_length=3, max_length=8)
    destination_icao: str = Field(..., min_length=3, max_length=8)
    cruise_altitude_ft: float = Field(default=35000.0, gt=0, le=55000)
    cruise_speed_kts: float = Field(default=450.0, gt=0, le=1000)
    fuel_capacity_kg: float = Field(default=19000.0, gt=0)
    fuel_remaining_kg: float = Field(default=8000.0, gt=0)
    fuel_flow_kg_per_hour: float = Field(default=2400.0, gt=0)


class SimulatedAircraftState(BaseModel):
    aircraft_id: str
    callsign: str
    route_id: str
    origin_icao: str
    destination_icao: str
    latitude: float
    longitude: float
    altitude_ft: float
    groundspeed_kts: float
    heading_deg: float
    vertical_rate_fpm: float = 0.0
    flight_phase: SimFlightPhase = SimFlightPhase.PARKED
    current_waypoint_index: int = 0
    total_waypoints: int = 2
    distance_traveled_nm: float = 0.0
    distance_remaining_nm: float = 0.0
    total_distance_nm: float = 0.0
    progress_pct: float = 0.0
    fuel_capacity_kg: float
    fuel_remaining_kg: float
    fuel_flow_kg_per_hour: float
    fuel_percentage: float
    estimated_endurance_seconds: float | None = None
    low_fuel_alerted: bool = False
    fuel_exhausted: bool = False
    arrived: bool = False
    grounded_by_failure: bool = False
    active_failures: list[dict[str, Any]] = Field(default_factory=list)
    route_geojson: dict[str, Any] | None = None
    source: str = "SIMULATED"


class SimulationState(BaseModel):
    simulation_id: str
    run_id: str = Field(default="")
    name: str
    status: SimulationStatus = SimulationStatus.CREATED
    speed_multiplier: float = 1.0
    sim_elapsed_seconds: float = 0.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    aircraft: list[SimulatedAircraftState] = Field(default_factory=list)
    event_count: int = 0
    disclaimer: str = (
        "Educational deterministic simulation — does not represent certified "
        "aircraft performance or operational ATC procedures."
    )


class CreateSimulationRequest(BaseModel):
    name: str = Field(default="SkyGuard Scenario", min_length=1, max_length=100)
    aircraft_configs: list[SimulationAircraftConfig] = Field(..., min_length=1)
    speed_multiplier: float = Field(default=10.0, ge=0.1, le=200.0)


class UpdateSpeedRequest(BaseModel):
    speed_multiplier: float = Field(..., ge=0.1, le=200.0)


class SimulationListResponse(BaseModel):
    items: list[SimulationState] = Field(default_factory=list)
    total: int = 0


class SimulationEventsResponse(BaseModel):
    simulation_id: str
    events: list[SimulationEvent] = Field(default_factory=list)
    total: int = 0
