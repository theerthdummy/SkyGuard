"""Pydantic schemas for Phase 3 Aviation Safety Intelligence Engine."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class RiskLevel(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class SafetyEventStatus(str, Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class SafetyRuleInfo(BaseModel):
    rule_id: str
    category: str
    description: str
    severity: RiskLevel
    weight: int
    threshold_notes: str


class TriggeredRule(BaseModel):
    rule_id: str
    category: str
    severity: RiskLevel
    score_contribution: int
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class SafetyAssessment(BaseModel):
    assessment_id: str
    aircraft_id: str
    simulation_id: str | None = None
    overall_risk_level: RiskLevel
    risk_score: int = Field(..., ge=0, le=100)
    contributing_factors: list[str] = Field(default_factory=list)
    triggered_rules: list[TriggeredRule] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    data_sources: list[str] = Field(default_factory=list)
    assessment_timestamp: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    disclaimer: str = (
        "Educational decision-support assessment only — not a substitute for "
        "certified aviation safety systems, ATC, dispatchers, or pilots."
    )


class SafetyEvent(BaseModel):
    event_id: str
    aircraft_id: str
    simulation_id: str | None = None
    event_type: str
    severity: RiskLevel
    description: str
    contributing_factors: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    source: str = "SIMULATED"
    status: SafetyEventStatus = SafetyEventStatus.OPEN


class SafetyAssessRequest(BaseModel):
    aircraft_id: str = Field(..., min_length=1)
    simulation_id: str | None = None
    route_distance_nm: float | None = Field(default=None, gt=0)
    reserve_minutes: float = Field(default=45.0, ge=0, le=240)
    include_conflict_check: bool = True


class UpdateSafetyEventStatusRequest(BaseModel):
    status: SafetyEventStatus


class SafetyEventsResponse(BaseModel):
    items: list[SafetyEvent] = Field(default_factory=list)
    total: int = 0


class SafetyRulesResponse(BaseModel):
    rules: list[SafetyRuleInfo] = Field(default_factory=list)
    total: int = 0
