"""Normalized Pydantic schemas for SkyGuard aviation data providers."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AircraftState(BaseModel):
    """Normalized live or simulated aircraft state vector."""

    icao24: str
    callsign: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    altitude: float | None = Field(
        default=None, description="Barometric/geometric altitude in meters"
    )
    ground_speed: float | None = Field(
        default=None, description="Ground speed in knots"
    )
    heading: float | None = Field(
        default=None, description="True track heading in degrees (0-360)"
    )
    vertical_rate: float | None = Field(
        default=None, description="Vertical rate in meters per second"
    )
    on_ground: bool | None = None
    source: Literal["opensky", "simulated"] = "opensky"
    last_updated: datetime | None = None


class TrafficResponse(BaseModel):
    """Response envelope for live airspace traffic queries."""

    aircraft: list[AircraftState] = Field(default_factory=list)
    count: int = 0
    source: str = "opensky"
    status: Literal["ok", "unconfigured", "rate_limited", "error", "cached"] = "ok"
    cached: bool = False
    retrieved_at: datetime | None = None
    bbox: dict[str, float] | None = None
    message: str | None = None


class WeatherObservation(BaseModel):
    """Normalized METAR weather observation."""

    station_id: str
    observation_time: datetime | None = None
    metar: str | None = None
    temperature: float | None = Field(default=None, description="Celsius")
    wind_speed: float | None = Field(default=None, description="Knots")
    wind_direction: float | None = Field(default=None, description="Degrees")
    visibility: str | float | None = None
    source: str = "aviationweather.gov"


class WeatherResponse(BaseModel):
    """Response envelope for METAR weather queries."""

    observations: list[WeatherObservation] = Field(default_factory=list)
    count: int = 0
    source: str = "aviationweather.gov"
    status: Literal["ok", "empty", "rate_limited", "error", "cached"] = "ok"
    cached: bool = False
    retrieved_at: datetime | None = None
    message: str | None = None


class TafForecast(BaseModel):
    """Normalized TAF forecast entry."""

    station_id: str
    issue_time: datetime | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    raw_taf: str | None = None
    source: str = "aviationweather.gov"


class TafResponse(BaseModel):
    """Response envelope for TAF forecast queries."""

    forecasts: list[TafForecast] = Field(default_factory=list)
    count: int = 0
    source: str = "aviationweather.gov"
    status: Literal["ok", "empty", "rate_limited", "error", "cached"] = "ok"
    cached: bool = False
    retrieved_at: datetime | None = None
    message: str | None = None


class SigmetAdvisory(BaseModel):
    """Normalized SIGMET / international SIGMET advisory."""

    advisory_id: str | None = None
    hazard: str | None = None
    raw_sigmet: str | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    fir_id: str | None = None
    altitude_low: float | None = None
    altitude_high: float | None = None
    source: str = "aviationweather.gov"


class SigmetResponse(BaseModel):
    """Response envelope for SIGMET queries."""

    sigmets: list[SigmetAdvisory] = Field(default_factory=list)
    count: int = 0
    source: str = "aviationweather.gov"
    status: Literal["ok", "empty", "rate_limited", "error", "cached"] = "ok"
    cached: bool = False
    retrieved_at: datetime | None = None
    message: str | None = None


class Runway(BaseModel):
    """Airport runway metadata from reference datasets."""

    runway_id: str | None = None
    length_ft: int | None = None
    width_ft: int | None = None
    surface: str | None = None
    lighted: bool | None = None
    closed: bool | None = None
    le_ident: str | None = None
    he_ident: str | None = None


class Airport(BaseModel):
    """Normalized airport reference record (OurAirports)."""

    icao: str
    iata: str | None = None
    name: str
    latitude: float
    longitude: float
    elevation: float | None = Field(default=None, description="Feet MSL")
    municipality: str | None = None
    country: str | None = None
    runways: list[Runway] = Field(default_factory=list)
    distance_nm: float | None = None
    source: str = "ourairports_reference"
    reference_only: bool = True


class AirportListResponse(BaseModel):
    """Response envelope for airport reference lookups."""

    airports: list[Airport] = Field(default_factory=list)
    count: int = 0
    dataset_loaded: bool = False
    source: str = "ourairports_reference"
    reference_only: bool = True
    disclaimer: str = (
        "OurAirports data is community reference data, not certified operational data."
    )
    message: str | None = None


class ProviderStatus(BaseModel):
    """Health/configuration summary for a single aviation data provider."""

    name: str
    configured: bool
    status: str
    cache_ttl_seconds: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class AviationStatusResponse(BaseModel):
    """Aggregated status for all backend aviation providers."""

    providers: list[ProviderStatus]
    disclaimer: str = (
        "SkyGuard is an educational simulation and decision-support prototype, "
        "not a certified air traffic control or flight dispatch system."
    )
