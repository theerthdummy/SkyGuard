"""Pydantic models for Phase 10C Flight Planner."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PlanValidationStatus(str, Enum):
    VALID = "VALID"
    WARNING = "WARNING"
    INVALID = "INVALID"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class PlannedWaypoint(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=16)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    waypoint_type: str = "USER_DEFINED"  # AIRPORT, USER_DEFINED


class ValidationFinding(BaseModel):
    category: str  # AIRCRAFT, AIRPORT, RUNWAY, ROUTE, FUEL, PERFORMANCE
    severity: str  # INFO, WARNING, ERROR
    status: PlanValidationStatus
    explanation: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    source: str = "skyguard"
    missing_information: list[str] = Field(default_factory=list)


class FlightPlanValidationResponse(BaseModel):
    status: PlanValidationStatus
    total_distance_nm: float | None = None
    estimated_duration_seconds: float | None = None
    estimated_fuel_required_kg: float | None = None
    estimated_fuel_remaining_kg: float | None = None
    findings: list[ValidationFinding] = Field(default_factory=list)
    assumptions: str = (
        "Direct great-circle geometric route (not a published ATC airway). "
        "Fuel/duration estimates assume constant cruise parameters when provided."
    )


class FlightPlan(BaseModel):
    plan_id: str
    name: str
    aircraft_id: str
    aircraft_registration: str | None = None
    callsign: str | None = None
    departure_icao: str
    destination_icao: str
    departure_runway: str | None = None
    destination_runway: str | None = None
    waypoints: list[PlannedWaypoint] = Field(default_factory=list)
    planned_departure_time: str | None = None
    cruise_altitude_ft: float | None = None
    cruise_speed_kts: float | None = None
    initial_fuel_kg: float | None = None
    payload_kg: float | None = None
    total_distance_nm: float | None = None
    route_geojson: dict[str, Any] | None = None
    validation_status: PlanValidationStatus = PlanValidationStatus.INSUFFICIENT_DATA
    validation_summary: FlightPlanValidationResponse | None = None
    aircraft_snapshot: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class CreateFlightPlanRequest(BaseModel):
    name: str = Field(default="Flight Plan", min_length=1, max_length=100)
    aircraft_id: str = Field(..., min_length=1, max_length=64)
    callsign: str | None = Field(default=None, max_length=16)
    departure_icao: str = Field(..., min_length=3, max_length=8)
    destination_icao: str = Field(..., min_length=3, max_length=8)
    departure_runway: str | None = None
    destination_runway: str | None = None
    waypoints: list[PlannedWaypoint] = Field(default_factory=list)
    planned_departure_time: str | None = None
    cruise_altitude_ft: float | None = Field(default=None, gt=0, le=60000)
    cruise_speed_kts: float | None = Field(default=None, gt=0, le=1200)
    initial_fuel_kg: float | None = Field(default=None, gt=0)
    payload_kg: float | None = Field(default=None, ge=0)
    notes: str | None = None


class UpdateFlightPlanRequest(BaseModel):
    name: str | None = None
    aircraft_id: str | None = None
    callsign: str | None = None
    departure_icao: str | None = None
    destination_icao: str | None = None
    departure_runway: str | None = None
    destination_runway: str | None = None
    waypoints: list[PlannedWaypoint] | None = None
    planned_departure_time: str | None = None
    cruise_altitude_ft: float | None = Field(default=None, gt=0, le=60000)
    cruise_speed_kts: float | None = Field(default=None, gt=0, le=1200)
    initial_fuel_kg: float | None = Field(default=None, gt=0)
    payload_kg: float | None = Field(default=None, ge=0)
    notes: str | None = None


class LaunchSimulationResponse(BaseModel):
    simulation_id: str
    run_id: str
    plan_id: str
    aircraft_id: str
    departure_icao: str
    destination_icao: str
    status: str
