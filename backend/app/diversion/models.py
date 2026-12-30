"""Pydantic models for Phase 9 Event-Triggered Diversion Decision Engine."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DiversionAnalysisStatus(str, Enum):
    TRIGGERED = "TRIGGERED"
    ANALYZING = "ANALYZING"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"
    SUPERSEDED = "SUPERSEDED"


class SuitabilityClassification(str, Enum):
    SUITABLE_WITH_AVAILABLE_DATA = "SUITABLE_WITH_AVAILABLE_DATA"
    CONDITIONALLY_SUITABLE = "CONDITIONALLY_SUITABLE"
    UNSUITABLE = "UNSUITABLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class TriggerPolicy(BaseModel):
    """Configurable trigger policy determining which Safety Engine events activate analysis."""

    eligible_categories: set[str] = Field(
        default_factory=lambda: {
            "FUEL_CRITICAL",
            "FUEL_LOW",
            "FUEL_INSUFFICIENT_ROUTE",
            "ENGINE_FAULT_GROUND",
            "FUEL_LEAK_AIRBORNE",
            "CABIN_PRESSURIZATION_LOSS",
            "ENGINE_PERF_DEGRADATION",
            "ADVERSE_WEATHER",
            "THUNDERSTORM_EXPOSURE",
            "LOW_VISIBILITY",
            "LOW_CEILING",
            "STRONG_WIND",
            "WIND_GUST",
            "ICING_ADVISORY",
            "TURBULENCE_ADVISORY",
            "CONFLICT_ADVISORY",
        }
    )
    minimum_severity: str = "HIGH"  # INFO, LOW, MODERATE, HIGH, CRITICAL
    eligible_statuses: set[str] = Field(
        default_factory=lambda: {"OPEN", "ACKNOWLEDGED"}
    )
    search_radius_nm: float = 300.0
    max_candidates: int = 5
    reserve_minutes: float = 45.0


class RankingWeights(BaseModel):
    """Configurable weights for deterministic multi-factor candidate ranking."""

    fuel_feasibility: float = 0.35
    weather: float = 0.25
    runway: float = 0.15
    distance: float = 0.15
    data_completeness: float = 0.10


class AircraftStateSnapshot(BaseModel):
    aircraft_id: str
    simulation_id: str | None = None
    simulation_run_id: str | None = None
    data_origin: str = "SIMULATED"
    latitude: float | None = None
    longitude: float | None = None
    altitude_ft: float | None = None
    groundspeed_kts: float | None = None
    heading_deg: float | None = None
    origin_icao: str | None = None
    destination_icao: str | None = None
    flight_phase: str | None = None
    fuel_capacity_kg: float | None = None
    fuel_remaining_kg: float | None = None
    fuel_flow_kg_per_hour: float | None = None
    captured_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )


class CandidateRunwayInfo(BaseModel):
    designator: str | None = None
    length_ft: float | None = None
    width_ft: float | None = None
    surface: str | None = None
    lighted: bool | None = None
    closed: bool | None = None


class CandidateWeatherInfo(BaseModel):
    status: str = "UNAVAILABLE"
    station_id: str | None = None
    freshness: str = "UNAVAILABLE"
    observation_time: datetime | None = None
    wind_speed_kt: float | None = None
    wind_gust_kt: float | None = None
    visibility: float | None = None
    ceiling_ft: float | None = None
    weather_phenomena: str | None = None
    raw_metar: str | None = None
    source: str = "aviationweather.gov"


class CandidateFuelInfo(BaseModel):
    status: str = "INSUFFICIENT_DATA"  # FEASIBLE, MARGINAL, INSUFFICIENT_FUEL, INSUFFICIENT_DATA
    estimated_distance_nm: float | None = None
    estimated_fuel_required_kg: float | None = None
    estimated_fuel_on_arrival_kg: float | None = None
    reserve_fuel_kg: float | None = None
    assumptions: str = (
        "Constant cruise fuel flow and direct great-circle track; "
        "excludes wind, climb/descent adjustments, and holding."
    )


class CandidateEvaluation(BaseModel):
    rank: int | None = None
    ident: str
    icao_code: str | None = None
    iata_code: str | None = None
    name: str
    airport_type: str
    latitude: float
    longitude: float
    distance_nm: float
    bearing_deg: float | None = None
    position_relative: str = "UNKNOWN"  # AHEAD, ABEAM, BEHIND, UNKNOWN
    has_runway_data: bool = False
    runway_summary: list[CandidateRunwayInfo] = Field(default_factory=list)
    operational_availability: str = "UNKNOWN"  # OurAirports does not prove live availability
    weather: CandidateWeatherInfo = Field(default_factory=CandidateWeatherInfo)
    fuel: CandidateFuelInfo = Field(default_factory=CandidateFuelInfo)
    suitability: SuitabilityClassification = SuitabilityClassification.INSUFFICIENT_DATA
    aggregate_score: float | None = None
    dimension_scores: dict[str, float | None] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    advantages: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    estimated_resolution_suitability: str = "INSUFFICIENT_DATA"
    missing_information: list[str] = Field(default_factory=list)
    route_geojson: dict[str, Any] | None = None


class DiversionDecisionHistoryItem(BaseModel):
    history_id: str
    analysis_id: str
    previous_status: str
    new_status: str
    actor_id: str
    reason: str | None = None
    notes: str | None = None
    selected_candidate_ident: str | None = None
    simulation_run_id: str | None = None
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )


class DiversionAnalysis(BaseModel):
    analysis_id: str
    source_safety_event_id: str
    aircraft_id: str
    simulation_id: str | None = None
    simulation_run_id: str | None = None
    data_origin: str = "SIMULATED"
    trigger_category: str
    trigger_severity: str
    trigger_description: str
    trigger_timestamp: datetime
    status: DiversionAnalysisStatus = DiversionAnalysisStatus.TRIGGERED
    aircraft_snapshot: AircraftStateSnapshot
    recommended_candidate_ident: str | None = None
    recommendation_note: str | None = None
    candidates: list[CandidateEvaluation] = Field(default_factory=list)
    provenance: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    decision_actor: str | None = None
    decision_reason: str | None = None
    decision_notes: str | None = None
    selected_candidate_ident: str | None = None
    simulation_run_id: str | None = None
    reassessment_count: int = 0
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    disclaimer: str = (
        "Educational event-triggered decision-support prototype only. "
        "Dispatcher approval is mandatory and never autonomously diverts aircraft."
    )


class DiversionDecisionRequest(BaseModel):
    decision: str  # APPROVED, REJECTED, MODIFICATION_REQUESTED
    actor_id: str
    reason: str | None = None
    notes: str | None = None
    selected_candidate_ident: str | None = None
    simulation_run_id: str | None = None


class DiversionStatusResponse(BaseModel):
    enabled: bool = True
    mode: str = "event_triggered_only"
    total_analyses: int = 0
    active_analyses: int = 0
    ready_for_review: int = 0
    trigger_policy: TriggerPolicy
    ranking_weights: RankingWeights
    disclaimer: str = (
        "Diversion engine activates ONLY on qualifying Safety Engine alerts; "
        "it does not run continuously or autonomously modify aircraft routes."
    )
