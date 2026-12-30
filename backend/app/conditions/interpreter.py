"""Unified Event & Failure Interpreter (Phase 10D.1).

Classifies natural-language descriptions across:
- AIRCRAFT_FAILURE
- WEATHER_HAZARD
- WILDLIFE_HAZARD
- AIRPORT_INCIDENT
- AIRSPACE_DISRUPTION
- INFRASTRUCTURE_DISRUPTION
- UNKNOWN

No external LLM is configured in this environment, so this module explicitly
reports interpreter_provider='deterministic_fallback' and never pretends to
be an LLM. It NEVER injects events itself; explicit confirmation is required.
"""

import threading
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.conditions.environment import get_env_entry
from app.simulation.failure_catalog import (
    ImplementationStatus,
    get_failure_entry,
)


class InterpretFailureRequest(BaseModel):
    description: str = Field(..., min_length=3, max_length=500)
    flight_phase: str | None = None
    scope: str | None = None


class UnifiedInterpretResponse(BaseModel):
    interpretation_id: str = Field(default_factory=lambda: f"int-{uuid.uuid4().hex[:10]}")
    original_description: str
    classification_group: str  # AIRCRAFT_FAILURE, WEATHER_HAZARD, WILDLIFE_HAZARD, AIRPORT_INCIDENT, AIRSPACE_DISRUPTION, INFRASTRUCTURE_DISRUPTION, UNKNOWN
    interpreted_component: str | None = None
    failure_id: str | None = None  # backward-compatible canonical ID alias
    canonical_event_id: str | None = None
    canonical_name: str | None = None
    implementation_status: str | None = None
    supported_for_injection: bool = False
    phase_eligible: bool | None = None
    expected_effect: str | None = None
    confidence: float = 0.0
    ambiguous: bool = False
    requires_clarification: bool = False
    explanation: str
    limitations: str = (
        "Deterministic fallback interpreter (no external LLM configured). "
        "Explicit user confirmation required. Does not fabricate aircraft damage."
    )
    interpreter_provider: str = "deterministic_fallback"
    confirmed: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


# Backward-compatibility alias for Phase 10D imports
InterpretFailureResponse = UnifiedInterpretResponse


class ConfirmInterpretationRequest(BaseModel):
    interpretation_id: str
    scope: str | None = None
    simulation_id: str | None = None
    aircraft_id: str | None = None


# (keywords, classification_group, canonical_id, confidence)
_UNIFIED_RULES: list[tuple[list[str], str, str, float]] = [
    # Wildlife hazards (checked BEFORE generic engine/runway!)
    (["bird strike", "hit a bird", "struck a bird", "bird impact", "fowl strike"], "WILDLIFE_HAZARD", "BIRD_STRIKE_SIM", 0.92),
    (["wildlife on runway", "animal on runway", "deer on runway", "dog on runway"], "WILDLIFE_HAZARD", "WILDLIFE_ON_RUNWAY_SIM", 0.9),
    (["birds near", "bird activity", "flock of birds", "birds around"], "WILDLIFE_HAZARD", "BIRD_ACTIVITY_AIRPORT_SIM", 0.86),
    # Weather hazards
    (["thunderstorm", "lightning", "convective", "storm cell"], "WEATHER_HAZARD", "THUNDERSTORM_SIM", 0.9),
    (["severe turbulence", "turbulence", "bumpy air"], "WEATHER_HAZARD", "SEVERE_TURBULENCE_SIM", 0.9),
    (["low visibility", "fog", "haze", "poor visibility"], "WEATHER_HAZARD", "LOW_VISIBILITY_SIM", 0.85),
    # Airport / airspace / infrastructure
    (["runway closed", "runway closure", "runway obstruction", "blocked runway"], "AIRPORT_INCIDENT", "RUNWAY_CLOSURE_SIM", 0.88),
    (["restricted airspace", "no-fly zone", "airspace closed"], "AIRSPACE_DISRUPTION", "RESTRICTED_AIRSPACE_SIM", 0.86),
    (["fuel service", "no fuel truck", "refueling outage"], "INFRASTRUCTURE_DISRUPTION", "FUEL_SERVICE_OUTAGE_SIM", 0.86),
    # Aircraft component failures
    (["left engine", "engine 1", "eng 1"], "AIRCRAFT_FAILURE", "LEFT_ENGINE_FAILURE", 0.9),
    (["right engine", "engine 2", "eng 2"], "AIRCRAFT_FAILURE", "RIGHT_ENGINE_FAILURE", 0.9),
    (["engine fire", "fire in engine"], "AIRCRAFT_FAILURE", "ENGINE_FIRE", 0.92),
    (["fuel leak", "fuel is leaking", "leaking fuel", "fuel burn", "losing fuel", "fuel drop"], "AIRCRAFT_FAILURE", "FUEL_LEAK_AIRBORNE", 0.9),
    (["cabin", "pressur", "oxygen", "depressur"], "AIRCRAFT_FAILURE", "CABIN_PRESSURIZATION_LOSS", 0.88),
    (["hydraulic pressure", "pressure loss"], "AIRCRAFT_FAILURE", "HYDRAULIC_PRESSURE_LOSS", 0.82),
    (["hydraulic"], "AIRCRAFT_FAILURE", "HYDRAULIC_CAUTION_GROUND", 0.75),
    (["generator", "electrical", "alternator"], "AIRCRAFT_FAILURE", "GENERATOR_FAILURE", 0.85),
    (["flap"], "AIRCRAFT_FAILURE", "FLAP_MALFUNCTION", 0.85),
    (["landing gear", "gear"], "AIRCRAFT_FAILURE", "LANDING_GEAR_MALFUNCTION", 0.85),
    (["airspeed", "pitot"], "AIRCRAFT_FAILURE", "AIRSPEED_INDICATION_FAILURE", 0.85),
    (["won't start", "ground fault", "engine fault"], "AIRCRAFT_FAILURE", "ENGINE_FAULT_GROUND", 0.8),
    (["engine", "thrust", "degrad", "power loss", "reduced power"], "AIRCRAFT_FAILURE", "ENGINE_PERF_DEGRADATION", 0.72),
]

_store_lock = threading.Lock()
_interpretations: dict[str, UnifiedInterpretResponse] = {}


def get_stored_interpretation(interpretation_id: str) -> UnifiedInterpretResponse | None:
    with _store_lock:
        return _interpretations.get(interpretation_id)


def mark_interpretation_confirmed(interpretation_id: str) -> None:
    with _store_lock:
        item = _interpretations.get(interpretation_id)
        if item is not None:
            _interpretations[interpretation_id] = item.model_copy(update={"confirmed": True})


def interpret_failure(req: InterpretFailureRequest) -> UnifiedInterpretResponse:
    text = req.description.strip().lower()
    hits: list[tuple[str, str, float]] = []
    for keywords, grp, cid, conf in _UNIFIED_RULES:
        if any(kw in text for kw in keywords):
            hits.append((grp, cid, conf))

    if not hits:
        resp = UnifiedInterpretResponse(
            original_description=req.description,
            classification_group="UNKNOWN",
            confidence=0.0,
            ambiguous=True,
            requires_clarification=True,
            explanation=(
                "Description did not match any known aircraft failure or environmental hazard. "
                "Please clarify the component or hazard."
            ),
        )
        with _store_lock:
            _interpretations[resp.interpretation_id] = resp
        return resp

    hits.sort(key=lambda x: x[2], reverse=True)
    top_grp, top_id, top_conf = hits[0]

    # Detect multi-domain compound descriptions (e.g. "engine stopped after bird strike")
    distinct_groups = {h[0] for h in hits}
    is_compound_wildlife_failure = (
        "WILDLIFE_HAZARD" in distinct_groups and "AIRCRAFT_FAILURE" in distinct_groups
    )

    if top_grp == "AIRCRAFT_FAILURE":
        if (
            top_id == "ENGINE_PERF_DEGRADATION"
            and any(w in text for w in ("ground", "parked", "taxi", "before takeoff", "stopped"))
        ):
            top_id = "ENGINE_FAULT_GROUND"
            top_conf = 0.82
        entry = get_failure_entry(top_id)
        phase_ok = (
            req.flight_phase.strip().upper() in entry.eligible_phases
            if req.flight_phase and entry
            else None
        )
        supported = bool(entry and entry.implementation_status == ImplementationStatus.SUPPORTED)
        ambiguous = is_compound_wildlife_failure
        can_inject = supported and (phase_ok is not False) and not ambiguous
        resp = UnifiedInterpretResponse(
            original_description=req.description,
            classification_group="AIRCRAFT_FAILURE",
            interpreted_component=entry.component if entry else None,
            failure_id=entry.failure_id if entry else None,
            canonical_event_id=entry.failure_id if entry else None,
            canonical_name=entry.display_name if entry else None,
            implementation_status=entry.implementation_status.value if entry else "UNAVAILABLE",
            supported_for_injection=can_inject,
            phase_eligible=phase_ok,
            expected_effect=entry.expected_effect if entry else None,
            confidence=top_conf,
            ambiguous=ambiguous,
            requires_clarification=ambiguous,
            explanation=(
                f"Classified as AIRCRAFT_FAILURE -> '{entry.display_name}' ({entry.implementation_status.value}). "
                + (
                    "Ambiguous compound event — please clarify."
                    if ambiguous
                    else ("Eligible for confirmed injection." if can_inject else "Cannot be injected (unsupported or ineligible phase).")
                )
            ),
        )
    else:
        env = get_env_entry(top_id)
        ambiguous = is_compound_wildlife_failure
        explanation = (
            f"Classified as {top_grp} -> '{env.display_name}' ({env.support_status.value}). "
            "This is an external/environmental event, NOT an aircraft component failure."
        )
        if is_compound_wildlife_failure:
            explanation += (
                " Compound description also mentions an engine/aircraft symptom; "
                "bird strike is the initiating wildlife hazard. No automatic aircraft damage is claimed — please clarify."
            )
        resp = UnifiedInterpretResponse(
            original_description=req.description,
            classification_group=top_grp,
            interpreted_component=env.category.value if env else top_grp,
            failure_id=None,
            canonical_event_id=env.condition_id if env else top_id,
            canonical_name=env.display_name if env else top_id,
            implementation_status=env.support_status.value if env else "UNAVAILABLE",
            supported_for_injection=bool(env and not ambiguous and top_conf >= 0.7),
            phase_eligible=True,
            expected_effect=env.description if env else None,
            confidence=top_conf,
            ambiguous=ambiguous,
            requires_clarification=ambiguous,
            explanation=explanation,
        )

    with _store_lock:
        _interpretations[resp.interpretation_id] = resp
    return resp
