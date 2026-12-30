"""Pydantic models for Phase 4 AI-Assisted Flight Decision Support."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class RecommendationCategory(str, Enum):
    ROUTE_CHANGE = "ROUTE_CHANGE"
    WEATHER_CAUTION = "WEATHER_CAUTION"
    FUEL_CAUTION = "FUEL_CAUTION"
    DIVERSION_CONSIDERATION = "DIVERSION_CONSIDERATION"
    TRAFFIC_AWARENESS = "TRAFFIC_AWARENESS"
    AIRPORT_SELECTION = "AIRPORT_SELECTION"
    DATA_QUALITY_WARNING = "DATA_QUALITY_WARNING"
    NO_ACTION_REQUIRED = "NO_ACTION_REQUIRED"


class RecommendationSeverity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RecommendationStatus(str, Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    DISMISSED = "DISMISSED"


class ExplanationDetail(BaseModel):
    what_was_detected: str
    why_it_matters: str
    supporting_observations: list[str] = Field(default_factory=list)
    source_timestamps: list[str] = Field(default_factory=list)
    confidence_or_uncertainty: str
    suggested_next_step: str
    limitations_and_assumptions: str


class DecisionContext(BaseModel):
    """Structured snapshot fed to the decision-support recommendation engine."""

    aircraft_id: str
    simulation_id: str | None = None
    data_source: str = "SIMULATED"
    latitude: float | None = None
    longitude: float | None = None
    altitude_ft: float | None = None
    groundspeed_kts: float | None = None
    flight_phase: str | None = None
    origin_icao: str | None = None
    destination_icao: str | None = None
    distance_remaining_nm: float | None = None
    fuel_remaining_kg: float | None = None
    fuel_capacity_kg: float | None = None
    fuel_flow_kg_per_hour: float | None = None
    fuel_percentage: float | None = None
    estimated_endurance_seconds: float | None = None
    reserve_fuel_kg: float | None = None
    estimated_fuel_at_destination_kg: float | None = None
    safety_risk_level: str = "INFO"
    safety_risk_score: int = 0
    triggered_safety_rules: list[dict[str, Any]] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    weather_observations: list[dict[str, Any]] = Field(default_factory=list)
    weather_forecasts: list[dict[str, Any]] = Field(default_factory=list)
    nearby_diversion_candidates: list[dict[str, Any]] = Field(default_factory=list)
    observation_timestamp: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )


class Recommendation(BaseModel):
    recommendation_id: str
    aircraft_id: str
    simulation_id: str | None = None
    category: RecommendationCategory
    severity: RecommendationSeverity
    title: str
    summary: str
    explanation: ExplanationDetail
    supporting_factors: list[str] = Field(default_factory=list)
    suggested_action: str
    confidence_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Advisory model/rule confidence, NOT probability of safety or incident.",
    )
    data_quality: str = "COMPLETE"
    source_references: list[str] = Field(default_factory=list)
    highlight_airport_ident: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    status: RecommendationStatus = RecommendationStatus.OPEN
    provider_used: str = "deterministic_fallback"
    advisory_only: bool = True


class AssessDecisionRequest(BaseModel):
    simulation_id: str | None = None
    route_distance_nm: float | None = Field(default=None, gt=0)
    reserve_minutes: float = Field(default=45.0, ge=0, le=240)
    weather_observations: list[dict[str, Any]] = Field(default_factory=list)
    weather_forecasts: list[dict[str, Any]] = Field(default_factory=list)


class UpdateRecommendationStatusRequest(BaseModel):
    status: RecommendationStatus


class RecommendationListResponse(BaseModel):
    items: list[Recommendation] = Field(default_factory=list)
    total: int = 0
    provider_status: str = "deterministic_fallback_active"


class AircraftDecisionSummaryResponse(BaseModel):
    aircraft_id: str
    total_recommendations: int
    open_count: int
    highest_severity: RecommendationSeverity | None = None
    latest_recommendations: list[Recommendation] = Field(default_factory=list)
    disclaimer: str = (
        "Advisory decision support only — no autonomous aircraft control or route modification."
    )
