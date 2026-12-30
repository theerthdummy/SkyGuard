"""Pydantic models for Phase 1D Fuel & Performance Engine."""

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


class FuelDataSource(str, Enum):
    MEASURED = "MEASURED"
    SIMULATED = "SIMULATED"
    ESTIMATED = "ESTIMATED"
    UNAVAILABLE = "UNAVAILABLE"


class FuelStatus(str, Enum):
    NOMINAL = "NOMINAL"
    CAUTION = "CAUTION"
    LOW = "LOW"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class AircraftPerformanceConfig(BaseModel):
    """Static aircraft performance envelope kept separate from live telemetry."""

    aircraft_type: str = Field(..., min_length=1, max_length=64)
    manufacturer: str | None = None
    model: str | None = None
    fuel_capacity_kg: float = Field(..., gt=0)
    maximum_takeoff_weight_kg: float | None = Field(default=None, gt=0)
    maximum_landing_weight_kg: float | None = Field(default=None, gt=0)
    cruise_speed_kts: float = Field(..., gt=0)
    maximum_speed_kts: float = Field(..., gt=0)
    typical_cruise_altitude_ft: float = Field(..., gt=0)
    climb_rate_fpm: float | None = Field(default=None, gt=0)
    descent_rate_fpm: float | None = Field(default=None, gt=0)
    fuel_flow_climb_kg_per_hour: float | None = Field(default=None, gt=0)
    fuel_flow_cruise_kg_per_hour: float = Field(..., gt=0)
    fuel_flow_descent_kg_per_hour: float | None = Field(default=None, gt=0)
    source: str = "skyguard_illustrative"
    configuration_type: str = "SIMULATED"
    notes: str | None = None


class FuelStateModel(BaseModel):
    """Derived fuel snapshot for an aircraft (never fabricates real aircraft fuel)."""

    aircraft_id: str
    fuel_capacity_kg: float | None = None
    fuel_remaining_kg: float | None = None
    fuel_flow_kg_per_hour: float | None = None
    fuel_percentage: float | None = None
    estimated_endurance_seconds: float | None = None
    estimated_range_nm: float | None = None
    fuel_status: FuelStatus = FuelStatus.UNKNOWN
    data_source: FuelDataSource = FuelDataSource.UNAVAILABLE
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class FuelCalculationRequest(BaseModel):
    distance_nm: float | None = Field(default=None, gt=0)
    route_id: str | None = None
    groundspeed_kts: float | None = Field(default=None, gt=0)
    fuel_flow_kg_per_hour: float | None = Field(default=None, gt=0)
    reserve_minutes: float = Field(default=45.0, ge=0, le=240)
    elapsed_seconds: float | None = Field(default=None, ge=0)


class FuelCalculationResponse(BaseModel):
    aircraft_id: str
    distance_nm: float | None = None
    groundspeed_kts: float | None = None
    fuel_flow_kg_per_hour: float | None = None
    estimated_duration_seconds: float | None = None
    estimated_trip_fuel_kg: float | None = None
    estimated_fuel_consumed_elapsed_kg: float | None = None
    reserve_fuel_kg: float | None = None
    estimated_fuel_remaining_at_destination_kg: float | None = None
    sufficient_estimated_fuel: bool | None = None
    fuel_status: FuelStatus = FuelStatus.UNKNOWN
    data_source: FuelDataSource = FuelDataSource.ESTIMATED
    disclaimer: str = (
        "Estimated prototype fuel calculation only — does not constitute regulatory "
        "compliance or operational dispatch approval."
    )
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class PerformanceListResponse(BaseModel):
    items: list[AircraftPerformanceConfig] = Field(default_factory=list)
    total: int = 0
