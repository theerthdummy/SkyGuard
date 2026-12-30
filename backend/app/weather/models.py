"""Pydantic models for Phase 8 Weather Intelligence & Route Risk Analysis."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class FreshnessStatus(str, Enum):
    FRESH = "FRESH"
    AGING = "AGING"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"


class WeatherHazardType(str, Enum):
    ADVERSE_WEATHER = "ADVERSE_WEATHER"
    THUNDERSTORM_EXPOSURE = "THUNDERSTORM_EXPOSURE"
    LOW_VISIBILITY = "LOW_VISIBILITY"
    LOW_CEILING = "LOW_CEILING"
    STRONG_WIND = "STRONG_WIND"
    WIND_GUST = "WIND_GUST"
    ICING_ADVISORY = "ICING_ADVISORY"
    TURBULENCE_ADVISORY = "TURBULENCE_ADVISORY"
    WEATHER_DATA_STALE = "WEATHER_DATA_STALE"
    WEATHER_DATA_UNAVAILABLE = "WEATHER_DATA_UNAVAILABLE"


class WeatherSeverity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class WeatherThresholds(BaseModel):
    """Configurable thresholds for weather severity evaluation."""

    low_visibility_sm_moderate: float = 3.0
    low_visibility_sm_high: float = 1.0
    low_ceiling_ft_moderate: float = 1000.0
    low_ceiling_ft_high: float = 500.0
    strong_wind_kt_moderate: float = 25.0
    strong_wind_kt_high: float = 35.0
    wind_gust_kt_moderate: float = 30.0
    wind_gust_kt_high: float = 40.0
    metar_fresh_seconds: float = 3600.0
    metar_stale_seconds: float = 7200.0
    corridor_width_nm: float = 50.0


class WeatherFreshness(BaseModel):
    status: FreshnessStatus
    age_seconds: float | None = None
    evaluated_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    reason: str | None = None


class CloudLayer(BaseModel):
    cover: str
    base_ft_agl: float | None = None


class WeatherObservation(BaseModel):
    """Normalized METAR observation; missing fields strictly remain None."""

    station_id: str
    observation_time: datetime | None = None
    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    latitude: float | None = None
    longitude: float | None = None
    wind_direction_deg: float | None = None
    wind_speed_kt: float | None = None
    wind_gust_kt: float | None = None
    visibility: float | None = None
    visibility_raw: str | None = None
    temperature_c: float | None = None
    dewpoint_c: float | None = None
    altimeter: float | None = None
    weather_phenomena: str | None = None
    cloud_layers: list[CloudLayer] = Field(default_factory=list)
    ceiling: float | None = None
    flight_category: str | None = None
    raw_metar: str | None = None
    source: str = "aviationweather.gov"
    freshness: WeatherFreshness | None = None
    is_historical: bool = False


class ForecastPeriod(BaseModel):
    time_from: datetime | None = None
    time_to: datetime | None = None
    change_indicator: str | None = None
    wind_direction_deg: float | None = None
    wind_speed_kt: float | None = None
    wind_gust_kt: float | None = None
    visibility: float | None = None
    weather_phenomena: str | None = None
    cloud_layers: list[CloudLayer] = Field(default_factory=list)


class WeatherForecast(BaseModel):
    """Normalized TAF forecast; missing fields strictly remain None."""

    station_id: str
    issue_time: datetime | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    forecast_periods: list[ForecastPeriod] = Field(default_factory=list)
    raw_taf: str | None = None
    source: str = "aviationweather.gov"
    freshness: WeatherFreshness | None = None
    is_historical: bool = False


class WeatherAdvisory(BaseModel):
    """Normalized SIGMET / AIRMET advisory."""

    advisory_id: str
    advisory_type: str  # ISIGMET, SIGMET, AIRMET
    hazard_type: str | None = None
    issuing_authority: str | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    geometry: dict[str, Any] | None = None
    altitude_min: float | None = None
    altitude_max: float | None = None
    description: str | None = None
    source: str = "aviationweather.gov"


class AirportWeatherSummary(BaseModel):
    airport_ident: str
    station_id: str | None = None
    station_matched: bool = False
    status: str = "unavailable"
    metar: WeatherObservation | None = None
    taf: WeatherForecast | None = None
    freshness: WeatherFreshness = Field(
        default_factory=lambda: WeatherFreshness(
            status=FreshnessStatus.UNAVAILABLE,
            reason="No weather observation retrieved.",
        )
    )
    message: str | None = None
    cached: bool = False
    disclaimer: str = (
        "Educational weather prototype — not a certified meteorological or flight-planning service."
    )


class RouteWeatherFinding(BaseModel):
    finding_id: str
    hazard_type: WeatherHazardType
    severity: WeatherSeverity
    affected_segment: str
    geographic_extent: dict[str, Any] | None = None
    valid_window: str | None = None
    source: str
    observation_timestamp: datetime | None = None
    explanation: str
    data_freshness: FreshnessStatus
    uncertainty: str = (
        "Educational deterministic check based on reported observations/advisories; "
        "absence of a finding does not guarantee safe weather conditions."
    )
    reference_id: str | None = None


class RouteWeatherAssessmentRequest(BaseModel):
    aircraft_id: str | None = None
    simulation_id: str | None = None
    origin_icao: str | None = None
    destination_icao: str | None = None
    alternate_icaos: list[str] = Field(default_factory=list)
    route_coordinates: list[list[float]] = Field(default_factory=list)  # [[lon, lat], ...]
    aircraft_position: list[float] | None = None  # [lon, lat]
    corridor_width_nm: float | None = None


class RouteWeatherAssessmentResponse(BaseModel):
    aircraft_id: str | None = None
    origin_icao: str | None = None
    destination_icao: str | None = None
    corridor_width_nm: float
    overall_severity: WeatherSeverity
    findings: list[RouteWeatherFinding] = Field(default_factory=list)
    airport_weather: dict[str, AirportWeatherSummary] = Field(default_factory=dict)
    advisories_checked: int = 0
    advisories_intersecting: list[WeatherAdvisory] = Field(default_factory=list)
    provider_status: str = "available"
    assessed_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    disclaimer: str = (
        "Advisory educational assessment. Absence of reported hazards does NOT imply a weather-safe route."
    )


class WeatherStatusResponse(BaseModel):
    provider: str = "aviationweather.gov"
    configured: bool = True
    status: str = "available"
    products: list[str] = Field(default_factory=lambda: ["metar", "taf", "isigmet", "airsigmet"])
    cache_ttl_seconds: int = 120
    cache_entries: int = 0
    stored_observations: int = 0
    stored_advisories: int = 0
    rate_limit_note: str = "AviationWeather.gov limit: 100 requests/minute."
    documentation_url: str = "https://aviationweather.gov/data/api/"
    last_error: str | None = None
