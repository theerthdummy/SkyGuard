"""Models for Phase 10D Environmental Conditions & Randomized Event Systems."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EnvCategory(str, Enum):
    WEATHER_DISRUPTION = "WEATHER_DISRUPTION"
    WILDLIFE_HAZARD = "WILDLIFE_HAZARD"
    AIRPORT_CONDITION = "AIRPORT_CONDITION"
    AIRSPACE_CONDITION = "AIRSPACE_CONDITION"
    EXTERNAL_EVENT = "EXTERNAL_EVENT"


class EnvSupportStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    INFORMATIONAL = "INFORMATIONAL"
    UNAVAILABLE = "UNAVAILABLE"


class EnvironmentalCatalogEntry(BaseModel):
    condition_id: str
    category: EnvCategory
    display_name: str
    description: str
    severity: str  # MODERATE, HIGH, CRITICAL
    support_status: EnvSupportStatus
    scope_type: str  # AIRPORT, REGION, AIRSPACE
    note: str = "SIMULATED scenario event — never represents live NOTAMs or real provider weather."


class EnvironmentalEvent(BaseModel):
    event_id: str
    condition_id: str
    category: EnvCategory
    severity: str
    scope: str  # Airport ICAO or region label
    description: str
    provenance: str = "SIMULATED"  # Strictly SIMULATED for injected/random events
    active: bool = True
    simulation_id: str | None = None
    simulation_run_id: str | None = None
    start_time: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    end_time: datetime | None = None


class InjectEnvEventRequest(BaseModel):
    condition_id: str
    scope: str = Field(..., min_length=2, max_length=32)
    simulation_id: str | None = None
    description: str | None = None


class RandomizedConfig(BaseModel):
    """Configurable stochastic scheduler (DISABLED by default).

    Probability is a simulation parameter only — NOT a real-world failure rate.
    """

    enabled: bool = False
    probability_per_check: float = Field(default=0.1, ge=0.0, le=1.0)
    max_events: int = Field(default=2, ge=0, le=20)
    cooldown_seconds: float = Field(default=120.0, ge=0.0)
    eligible_categories: list[str] = Field(default_factory=list)
    eligible_phases: list[str] = Field(default_factory=list)
    note: str = "Simulation parameter only — NOT a real-world statistical failure probability."


class RandomizedStatusResponse(BaseModel):
    kind: str  # failure | environment
    config: RandomizedConfig
    events_generated: int = 0
    last_check_at: datetime | None = None
    last_event_at: datetime | None = None
