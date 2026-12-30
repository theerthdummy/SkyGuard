"""Pydantic schemas for Phase 1C Navigation Engine."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class WaypointType(str, Enum):
    AIRPORT = "AIRPORT"
    USER_DEFINED = "USER_DEFINED"
    NAVAID = "NAVAID"


class Waypoint(BaseModel):
    waypoint_id: str
    identifier: str
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    altitude_constraint_ft: float | None = Field(default=None, ge=-1500.0, le=60000.0)
    waypoint_type: WaypointType = WaypointType.USER_DEFINED
    sequence_number: int = Field(..., ge=0)


class WaypointInput(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=32)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    altitude_constraint_ft: float | None = Field(default=None, ge=-1500.0, le=60000.0)
    waypoint_type: WaypointType = WaypointType.USER_DEFINED


class RouteSegment(BaseModel):
    from_identifier: str
    to_identifier: str
    distance_nm: float
    distance_km: float
    initial_bearing_deg: float
    final_bearing_deg: float
    estimated_duration_seconds: float | None = None


class FlightRoute(BaseModel):
    route_id: str
    aircraft_id: str | None = None
    origin_icao: str
    destination_icao: str
    waypoints: list[Waypoint]
    segments: list[RouteSegment]
    total_distance_nm: float
    total_distance_km: float
    groundspeed_kts: float | None = None
    estimated_duration_seconds: float | None = None
    initial_bearing: float
    final_bearing: float
    geometry_geojson: dict[str, Any]
    is_geometric_direct_only: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    disclaimer: str = (
        "Geometric great-circle route computed from airport coordinates. "
        "Does not represent an approved ATS airway, SID, STAR, or operational flight plan."
    )


class CreateRouteRequest(BaseModel):
    origin_icao: str = Field(..., min_length=3, max_length=8)
    destination_icao: str = Field(..., min_length=3, max_length=8)
    intermediate_waypoints: list[WaypointInput] = Field(default_factory=list)
    aircraft_id: str | None = None
    groundspeed_kts: float | None = Field(default=None, ge=0.0, le=1200.0)


class RouteSummaryResponse(BaseModel):
    route_id: str
    aircraft_id: str | None = None
    origin_icao: str
    destination_icao: str
    waypoint_count: int
    total_distance_nm: float
    total_distance_km: float
    initial_bearing: float
    final_bearing: float
    groundspeed_kts: float | None = None
    estimated_duration_seconds: float | None = None
    is_geometric_direct_only: bool = True
    created_at: datetime


class DistanceCalculationRequest(BaseModel):
    lat1: float = Field(..., ge=-90.0, le=90.0)
    lon1: float = Field(..., ge=-180.0, le=180.0)
    lat2: float = Field(..., ge=-90.0, le=90.0)
    lon2: float = Field(..., ge=-180.0, le=180.0)


class DistanceCalculationResponse(BaseModel):
    haversine_nm: float
    great_circle_nm: float
    distance_km: float


class BearingCalculationRequest(BaseModel):
    lat1: float = Field(..., ge=-90.0, le=90.0)
    lon1: float = Field(..., ge=-180.0, le=180.0)
    lat2: float = Field(..., ge=-90.0, le=90.0)
    lon2: float = Field(..., ge=-180.0, le=180.0)


class BearingCalculationResponse(BaseModel):
    initial_bearing_deg: float
    final_bearing_deg: float


class AircraftNavigationStatusResponse(BaseModel):
    aircraft_id: str
    route_id: str | None = None
    distance_remaining_nm: float | None = None
    bearing_to_next_waypoint_deg: float | None = None
    next_waypoint_identifier: str | None = None
    estimated_duration_remaining_seconds: float | None = None
    note: str | None = None
