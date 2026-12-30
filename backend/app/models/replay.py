"""Pydantic models for Phase 7 Historical Flight Replay & Event Reconstruction."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.models.monitoring import MonitoringEvent

PLAYBACK_SPEEDS: list[float] = [0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0]


class TrackDataOrigin(str, Enum):
    REAL = "REAL"
    SIMULATED = "SIMULATED"


class ReplayPlaybackStatus(str, Enum):
    IDLE = "IDLE"
    PLAYING = "PLAYING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    ENDED = "ENDED"


class AircraftTrackPoint(BaseModel):
    """Single persisted historical position observation."""

    id: int | None = None
    aircraft_id: str
    simulation_id: str | None = None
    data_origin: TrackDataOrigin
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    altitude_ft: float | None = None
    groundspeed_kts: float | None = Field(default=None, ge=0.0)
    heading_deg: float | None = None
    vertical_rate_fpm: float | None = None
    flight_phase: str | None = None
    recorded_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    source_timestamp: datetime | None = None
    source: str = "skyguard"


class TrackGap(BaseModel):
    """Detected observation gap between two consecutive track points."""

    start_timestamp: datetime
    end_timestamp: datetime
    gap_seconds: float


class ReplayFlightSummary(BaseModel):
    """Aggregated summary for a recorded historical flight or simulation track."""

    aircraft_id: str
    simulation_id: str | None = None
    data_origin: TrackDataOrigin
    source: str
    recording_date: str
    first_timestamp: datetime
    last_timestamp: datetime
    duration_seconds: float
    point_count: int
    event_count: int = 0
    min_altitude_ft: float | None = None
    max_altitude_ft: float | None = None
    max_groundspeed_kts: float | None = None


class ReplayAvailabilityResponse(BaseModel):
    has_recorded_data: bool = False
    total_points: int = 0
    total_flights: int = 0
    real_flights: int = 0
    simulated_flights: int = 0
    flights: list[ReplayFlightSummary] = Field(default_factory=list)
    disclaimer: str = (
        "Historical replay uses only recorded observations. "
        "Interpolated positions are explicitly labeled and are never stored as observations."
    )


class ReplayTrackResponse(BaseModel):
    aircraft_id: str
    simulation_id: str | None = None
    data_origin: TrackDataOrigin | None = None
    points: list[AircraftTrackPoint] = Field(default_factory=list)
    total_points: int = 0
    sampled: bool = False
    sample_step: int = 1
    first_timestamp: datetime | None = None
    last_timestamp: datetime | None = None
    duration_seconds: float = 0.0
    gaps: list[TrackGap] = Field(default_factory=list)
    message: str | None = None


class ReplayEventsResponse(BaseModel):
    aircraft_id: str
    simulation_id: str | None = None
    events: list[MonitoringEvent] = Field(default_factory=list)
    total: int = 0


class ReplayPosition(BaseModel):
    """Position state at the current replay cursor timestamp."""

    aircraft_id: str
    simulation_id: str | None = None
    data_origin: TrackDataOrigin
    source: str
    timestamp: datetime
    latitude: float
    longitude: float
    altitude_ft: float | None = None
    groundspeed_kts: float | None = None
    heading_deg: float | None = None
    vertical_rate_fpm: float | None = None
    flight_phase: str | None = None
    is_interpolated: bool = False
    in_gap: bool = False
    observation_index: int = 0
    prev_timestamp: datetime | None = None
    next_timestamp: datetime | None = None


class LoadReplayRequest(BaseModel):
    aircraft_id: str
    simulation_id: str | None = None
    data_origin: TrackDataOrigin | None = None
    from_ts: str | None = None
    to_ts: str | None = None


class SeekReplayRequest(BaseModel):
    timestamp: datetime


class SetReplaySpeedRequest(BaseModel):
    speed_multiplier: float


class ReplayStateResponse(BaseModel):
    status: ReplayPlaybackStatus = ReplayPlaybackStatus.IDLE
    aircraft_id: str | None = None
    simulation_id: str | None = None
    data_origin: TrackDataOrigin | None = None
    speed_multiplier: float = 1.0
    available_speeds: list[float] = Field(default_factory=lambda: list(PLAYBACK_SPEEDS))
    current_timestamp: datetime | None = None
    first_timestamp: datetime | None = None
    last_timestamp: datetime | None = None
    duration_seconds: float = 0.0
    progress_pct: float = 0.0
    point_count: int = 0
    current_index: int = 0
    position: ReplayPosition | None = None
    track_coordinates: list[list[float]] = Field(default_factory=list)
    gaps: list[TrackGap] = Field(default_factory=list)
    past_events: list[MonitoringEvent] = Field(default_factory=list)
    active_events: list[MonitoringEvent] = Field(default_factory=list)
    upcoming_events: list[MonitoringEvent] = Field(default_factory=list)
    message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
