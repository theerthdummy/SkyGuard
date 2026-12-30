"""Pydantic models for Phase 10J In-Flight Recoverable Failures & Tactical Resolution."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class RecoverableFailureId(str, Enum):
    TRANSPONDER_FAILURE_AIRBORNE = "TRANSPONDER_FAILURE_AIRBORNE"
    TCAS_FAILURE_AIRBORNE = "TCAS_FAILURE_AIRBORNE"
    GNSS_DEGRADATION_AIRBORNE = "GNSS_DEGRADATION_AIRBORNE"
    RADIO_COMMUNICATION_FAILURE_AIRBORNE = "RADIO_COMMUNICATION_FAILURE_AIRBORNE"
    ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE = "ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE"
    WEATHER_RADAR_FAILURE_AIRBORNE = "WEATHER_RADAR_FAILURE_AIRBORNE"


class RecoveryLifecycleStatus(str, Enum):
    DETECTED = "DETECTED"
    ASSESSED = "ASSESSED"
    CORRECTIVE_ACTION_PROPOSED = "CORRECTIVE_ACTION_PROPOSED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    EXECUTED = "EXECUTED"
    VERIFYING = "VERIFYING"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"
    ACTION_FAILED = "ACTION_FAILED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    ESCALATED = "ESCALATED"


class CorrectiveActionType(str, Enum):
    ADJUST_HEADING = "ADJUST_HEADING"
    ADJUST_ALTITUDE = "ADJUST_ALTITUDE"
    HOLD_TRAJECTORY = "HOLD_TRAJECTORY"
    RESTORE_SYSTEM = "RESTORE_SYSTEM"
    REASSESS_ROUTE = "REASSESS_ROUTE"


class RecoverableFailureEntry(BaseModel):
    failure_id: RecoverableFailureId
    category: str = "IN_FLIGHT_RECOVERABLE"
    display_name: str
    description: str
    severity: str  # LOW, MODERATE, HIGH
    subsystem: str  # TRANSPONDER, TCAS, GNSS, RADIO, ALTITUDE_SENSOR, WEATHER_RADAR
    safety_event_type: str
    simulation_effects: list[str]
    resolution_options: list[CorrectiveActionType]
    triggers_emergency_diversion: bool = False
    disclaimer: str = (
        "SIMULATED educational scenario — not certified flight-control or ATC procedures."
    )


class ValidationResult(BaseModel):
    valid: bool
    checks_passed: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    simulation_screening_note: str = (
        "Screened using illustrative simulation parameters (5 NM horizontal / 1000 ft vertical), "
        "not certified separation minima or TCAS RA logic."
    )


class ProposedCorrectiveAction(BaseModel):
    action_id: str
    action_type: CorrectiveActionType
    aircraft_id: str
    current_state: dict[str, Any]
    proposed_state: dict[str, Any]
    reason: str
    data_used: list[str] = Field(default_factory=list)
    confidence: str = "MEDIUM"  # LOW, MEDIUM, HIGH, UNKNOWN
    uncertainty_note: str | None = None
    validation: ValidationResult
    requires_dispatcher_approval: bool = True
    data_origin: str = "SIMULATED"


class AffectedAircraftInfo(BaseModel):
    aircraft_id: str
    callsign: str
    distance_nm: float
    vertical_diff_ft: float
    awareness_impact: str


class RecoveryAuditEntry(BaseModel):
    audit_id: str
    condition_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    actor: str
    action: str
    previous_status: str | None = None
    resulting_status: str
    detail: str | None = None
    data_origin: str = "SIMULATED"


class RecoverableCondition(BaseModel):
    condition_id: str
    simulation_id: str
    simulation_run_id: str | None = None
    aircraft_id: str
    callsign: str
    failure_id: RecoverableFailureId
    category: str = "IN_FLIGHT_RECOVERABLE"
    severity: str
    subsystem: str
    status: RecoveryLifecycleStatus = RecoveryLifecycleStatus.DETECTED
    triggers_emergency_diversion: bool = False
    subsystem_state: dict[str, Any] = Field(default_factory=dict)
    impact_summary: str
    available_data: dict[str, Any] = Field(default_factory=dict)
    nearby_traffic: list[AffectedAircraftInfo] = Field(default_factory=list)
    proposed_actions: list[ProposedCorrectiveAction] = Field(default_factory=list)
    selected_action_id: str | None = None
    approval_actor: str | None = None
    approval_reason: str | None = None
    verification_note: str | None = None
    data_origin: str = "SIMULATED"
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    history: list[RecoveryAuditEntry] = Field(default_factory=list)


class InjectRecoverableRequest(BaseModel):
    simulation_id: str
    aircraft_id: str
    failure_id: RecoverableFailureId


class RecoveryDecisionRequest(BaseModel):
    action_id: str | None = None
    actor: str = Field(default="operator-local-demo", min_length=1, max_length=64)
    reason: str | None = Field(default=None, max_length=400)


class EscalateRecoveryRequest(BaseModel):
    actor: str = Field(default="operator-local-demo", min_length=1, max_length=64)
    reason: str = Field(..., min_length=1, max_length=400)
