"""Pydantic models for Phase 10B Fleet Manager & Aircraft Configuration."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ProvenanceStatus(str, Enum):
    VERIFIED = "VERIFIED"
    USER_CONFIGURED = "USER_CONFIGURED"
    UNKNOWN = "UNKNOWN"


class SpecField(BaseModel):
    value: float | int | str | None = None
    unit: str | None = None
    source_name: str | None = None
    source_url: str | None = None
    status: ProvenanceStatus = ProvenanceStatus.UNKNOWN
    verified_at: datetime | None = None


class CatalogueModel(BaseModel):
    catalogue_id: str
    manufacturer: str
    model: str
    family: str
    category: str  # Narrowbody, Widebody, Regional Jet, Turboprop, General Aviation
    engine_count: int | None = None
    engine_type: str | None = None  # Turbofan, Turboprop, Piston
    source_name: str
    source_url: str
    verification_note: str = (
        "Identity & engine family from manufacturer documentation. "
        "Variant-specific weights/fuel/performance specs remain UNKNOWN until verified or configured by user."
    )
    specs: dict[str, SpecField] = Field(default_factory=dict)


class AircraftCharacteristics(BaseModel):
    """Optional aircraft physical & weight parameters; missing strictly stays None."""

    passenger_capacity: int | None = Field(default=None, gt=0)
    cargo_capacity_kg: float | None = Field(default=None, ge=0)
    max_takeoff_weight_kg: float | None = Field(default=None, gt=0)
    max_landing_weight_kg: float | None = Field(default=None, gt=0)
    empty_weight_kg: float | None = Field(default=None, gt=0)
    max_fuel_capacity_kg: float | None = Field(default=None, gt=0)
    max_range_nm: float | None = Field(default=None, gt=0)
    cruise_speed_kts: float | None = Field(default=None, gt=0, le=1200)
    max_operating_speed_kts: float | None = Field(default=None, gt=0, le=1200)
    service_ceiling_ft: float | None = Field(default=None, gt=0, le=60000)
    wingspan_m: float | None = Field(default=None, gt=0)
    length_m: float | None = Field(default=None, gt=0)


class AircraftPerformanceConfig(BaseModel):
    """Optional simulation/performance parameters; missing strictly stays None."""

    fuel_flow_cruise_kg_per_hour: float | None = Field(default=None, gt=0)
    climb_rate_fpm: float | None = Field(default=None, gt=0)
    descent_rate_fpm: float | None = Field(default=None, gt=0)
    takeoff_distance_ft: float | None = Field(default=None, gt=0)
    landing_distance_ft: float | None = Field(default=None, gt=0)
    operating_limits_notes: str | None = None


class FleetAircraft(BaseModel):
    aircraft_id: str
    registration: str | None = Field(default=None, max_length=24)
    callsign: str | None = Field(default=None, max_length=16)
    fleet_group: str = "General"
    manufacturer: str
    model: str
    category: str = "Custom"
    engine_count: int | None = Field(default=None, ge=1, le=8)
    engine_type: str | None = None
    is_custom: bool = False
    catalogue_id: str | None = None
    characteristics: AircraftCharacteristics = Field(default_factory=AircraftCharacteristics)
    performance: AircraftPerformanceConfig = Field(default_factory=AircraftPerformanceConfig)
    provenance: dict[str, SpecField] = Field(default_factory=dict)
    notes: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class CreateFleetAircraftRequest(BaseModel):
    aircraft_id: str | None = None
    registration: str | None = Field(default=None, max_length=24)
    callsign: str | None = Field(default=None, max_length=16)
    fleet_group: str = "General"
    manufacturer: str = Field(..., min_length=1, max_length=64)
    model: str = Field(..., min_length=1, max_length=64)
    category: str = "Custom"
    engine_count: int | None = Field(default=None, ge=1, le=8)
    engine_type: str | None = None
    is_custom: bool = False
    catalogue_id: str | None = None
    characteristics: AircraftCharacteristics = Field(default_factory=AircraftCharacteristics)
    performance: AircraftPerformanceConfig = Field(default_factory=AircraftPerformanceConfig)
    notes: str | None = None


class UpdateFleetAircraftRequest(BaseModel):
    registration: str | None = Field(default=None, max_length=24)
    callsign: str | None = Field(default=None, max_length=16)
    fleet_group: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    category: str | None = None
    engine_count: int | None = Field(default=None, ge=1, le=8)
    engine_type: str | None = None
    characteristics: AircraftCharacteristics | None = None
    performance: AircraftPerformanceConfig | None = None
    notes: str | None = None


class FleetSummaryResponse(BaseModel):
    total_aircraft: int = 0
    catalogue_backed: int = 0
    custom_aircraft: int = 0
    by_manufacturer: dict[str, int] = Field(default_factory=dict)
    by_category: dict[str, int] = Field(default_factory=dict)
    by_engine_type: dict[str, int] = Field(default_factory=dict)


class FleetValidationResponse(BaseModel):
    valid: bool
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)
