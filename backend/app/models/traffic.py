"""Normalized Pydantic schemas for Phase 2 Live Aviation Traffic (OpenSky)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class LiveTrafficAircraft(BaseModel):
    """Full normalized OpenSky state-vector record (REAL source only)."""

    icao24: str
    callsign: str | None = None
    origin_country: str | None = None
    time_position: int | None = None
    last_contact: int | None = None
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    baro_altitude_ft: float | None = None
    geo_altitude_ft: float | None = None
    on_ground: bool | None = None
    velocity_kts: float | None = None
    true_track_deg: float | None = None
    vertical_rate_fpm: float | None = None
    squawk: str | None = None
    spi: bool | None = None
    position_source: int | None = None
    source: Literal["REAL"] = "REAL"
    provider: str = "opensky"
    last_updated: datetime | None = None
    freshness_seconds: float | None = None
    stale: bool = False


class LiveTrafficResponse(BaseModel):
    items: list[LiveTrafficAircraft] = Field(default_factory=list)
    count: int = 0
    provider: str = "opensky"
    status: Literal["ok", "cached", "unconfigured", "rate_limited", "error"] = "ok"
    cached: bool = False
    retrieved_at: datetime | None = None
    bbox: dict[str, float] | None = None
    message: str | None = None


class TrafficProviderStatus(BaseModel):
    provider: str = "opensky"
    configured: bool
    status: str
    cache_ttl_seconds: int
    cache_entries: int
    last_successful_fetch: datetime | None = None
    cached_aircraft_count: int = 0
    note: str = (
        "OpenSky OAuth2 credentials stay strictly server-side. "
        "No live traffic is fabricated when unconfigured or rate-limited."
    )
