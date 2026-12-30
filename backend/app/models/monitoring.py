"""Pydantic models for Phase 6 Flight Monitoring & Operational Event Timeline."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EventCategory(str, Enum):
    AIRCRAFT_POSITION_UPDATE = "AIRCRAFT_POSITION_UPDATE"
    FLIGHT_PHASE_CHANGE = "FLIGHT_PHASE_CHANGE"
    AIRCRAFT_DEPARTURE = "AIRCRAFT_DEPARTURE"
    AIRCRAFT_ARRIVAL = "AIRCRAFT_ARRIVAL"
    ROUTE_CHANGE = "ROUTE_CHANGE"
    WAYPOINT_REACHED = "WAYPOINT_REACHED"
    FUEL_WARNING = "FUEL_WARNING"
    WEATHER_WARNING = "WEATHER_WARNING"
    TRAFFIC_WARNING = "TRAFFIC_WARNING"
    SAFETY_ASSESSMENT = "SAFETY_ASSESSMENT"
    AI_RECOMMENDATION = "AI_RECOMMENDATION"
    DISPATCH_DECISION = "DISPATCH_DECISION"
    SIMULATION_STARTED = "SIMULATION_STARTED"
    SIMULATION_PAUSED = "SIMULATION_PAUSED"
    SIMULATION_RESUMED = "SIMULATION_RESUMED"
    SIMULATION_STOPPED = "SIMULATION_STOPPED"
    SYSTEM_WARNING = "SYSTEM_WARNING"


class EventDataOrigin(str, Enum):
    REAL = "REAL"
    SIMULATED = "SIMULATED"
    SYSTEM = "SYSTEM"


class MonitoringEvent(BaseModel):
    event_id: str
    event_type: EventCategory
    severity: str = "INFO"
    source_module: str
    aircraft_id: str | None = None
    simulation_id: str | None = None
    recommendation_id: str | None = None
    decision_id: str | None = None
    title: str
    description: str
    event_timestamp: datetime
    recorded_timestamp: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    location: dict[str, float] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    data_origin: EventDataOrigin = EventDataOrigin.SYSTEM


class MonitoringEventListResponse(BaseModel):
    items: list[MonitoringEvent] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class AircraftTimelineResponse(BaseModel):
    aircraft_id: str
    events: list[MonitoringEvent] = Field(default_factory=list)
    total: int = 0


class MonitoringSummaryResponse(BaseModel):
    active_real_aircraft: int = 0
    active_simulated_aircraft: int = 0
    active_safety_events: int = 0
    pending_recommendations: int = 0
    pending_dispatcher_decisions: int = 0
    total_recorded_events: int = 0
    recent_events: list[MonitoringEvent] = Field(default_factory=list)
    disclaimer: str = (
        "Educational monitoring prototype — not a certified air traffic management system."
    )
