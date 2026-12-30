"""Pydantic models for Phase 5 Dispatcher Decision & Approval Workflow."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DecisionStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED"


class DecisionRecord(BaseModel):
    decision_id: str
    recommendation_id: str
    safety_event_id: str | None = None
    aircraft_id: str
    simulation_id: str | None = None
    decision_status: DecisionStatus = DecisionStatus.PENDING_REVIEW
    decision_reason: str | None = None
    dispatcher_id: str | None = None
    dispatcher_notes: str | None = None
    recommendation_title: str | None = None
    recommendation_category: str | None = None
    recommendation_severity: str | None = None
    highlight_airport_ident: str | None = None
    created_at: datetime
    updated_at: datetime


class DecisionHistoryEntry(BaseModel):
    history_id: str
    decision_id: str
    previous_status: str | None = None
    new_status: str
    actor_id: str
    reason: str | None = None
    notes: str | None = None
    timestamp: datetime


class CreateDecisionRequest(BaseModel):
    recommendation_id: str = Field(..., min_length=1)
    safety_event_id: str | None = None
    aircraft_id: str | None = None
    simulation_id: str | None = None
    dispatcher_id: str = Field(default="dispatcher-1", min_length=1)
    dispatcher_notes: str | None = None


class UpdateDecisionRequest(BaseModel):
    decision_status: DecisionStatus
    actor_id: str = Field(..., min_length=1)
    decision_reason: str | None = None
    dispatcher_notes: str | None = None


class DecisionListResponse(BaseModel):
    items: list[DecisionRecord] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class DecisionHistoryResponse(BaseModel):
    decision_id: str
    history: list[DecisionHistoryEntry] = Field(default_factory=list)
    total: int = 0


class DecisionSummaryResponse(BaseModel):
    total: int = 0
    pending_count: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    modification_requested_count: int = 0
    disclaimer: str = (
        "Educational prototype workflow only — decisions are not certified "
        "operational dispatch approvals and do not auto-execute."
    )
