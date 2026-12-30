"""LangGraph node implementations for SkyGuard Phase 10G.2.

Reuses existing deterministic Safety, Weather, Fuel, and Diversion modules.
No external LLM calls, no native interrupt(), no route execution.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from app.agentic.state import SupervisorState
from app.database.airport_db_repository import AirportDBRepository
from langgraph.types import interrupt
from app.diversion.candidate_finder import find_candidates
from app.diversion.models import AircraftStateSnapshot, RankingWeights, TriggerPolicy
from app.diversion.provenance import collect_provenance
from app.diversion.ranking import rank_candidates
from app.diversion.suitability import evaluate_candidate
from app.diversion.trigger import should_trigger_diversion
from app.models.safety import RiskLevel, SafetyEvent, SafetyEventStatus
from app.weather.service import WeatherIntelligenceService


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _coerce_enum(enum_cls, value: str | None, default):
    if not value:
        return default
    try:
        return enum_cls(str(value).upper())
    except Exception:
        return default


def _build_safety_event(state: SupervisorState) -> SafetyEvent:
    return SafetyEvent(
        event_id=str(state.get("source_event_id") or ""),
        aircraft_id=str(state.get("aircraft_id") or ""),
        simulation_id=state.get("aircraft_telemetry", {}).get("simulation_id"),
        event_type=str(state.get("event_category") or ""),
        severity=_coerce_enum(RiskLevel, state.get("event_severity"), RiskLevel.INFO),
        description=f"Agentic orchestration evaluation for {state.get('event_category') or 'UNKNOWN'}",
        status=_coerce_enum(SafetyEventStatus, state.get("event_status"), SafetyEventStatus.OPEN),
        source=str(state.get("data_origin") or "SIMULATED"),
    )


def _build_snapshot(state: SupervisorState) -> AircraftStateSnapshot:
    telem = state.get("aircraft_telemetry") or {}
    fuel = state.get("fuel_state") or {}
    return AircraftStateSnapshot(
        aircraft_id=str(state.get("aircraft_id") or ""),
        simulation_id=telem.get("simulation_id"),
        data_origin=str(state.get("data_origin") or "SIMULATED"),
        latitude=telem.get("latitude"),
        longitude=telem.get("longitude"),
        altitude_ft=telem.get("altitude_ft"),
        groundspeed_kts=telem.get("groundspeed_kts"),
        heading_deg=telem.get("heading_deg"),
        origin_icao=state.get("origin") or telem.get("origin_icao"),
        destination_icao=state.get("destination") or telem.get("destination_icao"),
        flight_phase=telem.get("flight_phase"),
        fuel_capacity_kg=fuel.get("fuel_capacity_kg"),
        fuel_remaining_kg=fuel.get("fuel_remaining_kg"),
        fuel_flow_kg_per_hour=fuel.get("fuel_flow_kg_per_hour"),
    )


class SupervisorNodes:
    """Dependency-injected node container reusing existing SkyGuard services."""

    def __init__(
        self,
        *,
        airport_repo: AirportDBRepository | None = None,
        weather_service: WeatherIntelligenceService | None = None,
        policy: TriggerPolicy | None = None,
        weights: RankingWeights | None = None,
    ) -> None:
        self.airport_repo = airport_repo or AirportDBRepository()
        self.weather_service = weather_service
        self.policy = policy or TriggerPolicy()
        self.weights = weights or RankingWeights()

    async def monitor_node(self, state: SupervisorState) -> dict[str, Any]:
        """Validate event identity, run_id, and capture deterministic provenance (zero LLM)."""
        errors: list[dict[str, Any]] = []
        event_id = (state.get("source_event_id") or "").strip()
        aircraft_id = (state.get("aircraft_id") or "").strip()

        if not event_id or not aircraft_id:
            errors.append(
                {
                    "node": "monitor_node",
                    "error": "INVALID_EVENT_IDENTITY",
                    "detail": "source_event_id and aircraft_id are required.",
                }
            )
            return {
                "triage_decision": "END_NOMINAL",
                "triage_reason": "Missing event identity (source_event_id or aircraft_id).",
                "approval_status": "NOT_REQUIRED",
                "execution_status": "NOT_EXECUTED",
                "errors": errors,
                "timestamps": {"monitor_at": _now_iso()},
            }

        origin = str(state.get("data_origin") or "SYSTEM").upper()
        return {
            "data_origin": origin if origin in ("REAL", "SIMULATED", "SYSTEM") else "SYSTEM",
            "execution_status": "NOT_EXECUTED",
            "provenance": [
                {
                    "source": "SafetyEngine",
                    "category": "EVENT",
                    "detail": f"{event_id}:{state.get('event_category')}:{origin}",
                }
            ],
            "timestamps": {"monitor_at": _now_iso()},
            "_seen_event_ids": [event_id],
        }

    async def triage_router(self, state: SupervisorState) -> dict[str, Any]:
        """Reuse existing deterministic diversion trigger rules & reject stale run IDs."""
        if state.get("triage_decision") == "END_NOMINAL":
            return {"timestamps": {"triage_at": _now_iso()}}

        # Stale simulation_run_id protection
        event_run = state.get("simulation_run_id")
        expected_run = state.get("expected_run_id")
        if expected_run is not None and event_run != expected_run:
            return {
                "triage_decision": "END_REJECTED_STALE",
                "triage_reason": (
                    f"Stale event rejected: event run_id='{event_run}' "
                    f"does not match current run_id='{expected_run}'."
                ),
                "approval_status": "NOT_REQUIRED",
                "execution_status": "NOT_EXECUTED",
                "errors": [
                    {
                        "node": "triage_router",
                        "error": "STALE_SIMULATION_RUN_ID",
                        "detail": f"expected={expected_run} actual={event_run}",
                    }
                ],
                "timestamps": {"triage_at": _now_iso()},
            }

        event = _build_safety_event(state)
        eligible, reason = should_trigger_diversion(event, self.policy)
        if not eligible:
            return {
                "triage_decision": "END_NOMINAL",
                "triage_reason": reason,
                "approval_status": "NOT_REQUIRED",
                "execution_status": "NOT_EXECUTED",
                "timestamps": {"triage_at": _now_iso()},
            }

        return {
            "triage_decision": "INVESTIGATE",
            "triage_reason": reason,
            "approval_status": "PENDING_REVIEW",
            "execution_status": "NOT_EXECUTED",
            "timestamps": {"triage_at": _now_iso()},
        }

    async def weather_notam_agent(self, state: SupervisorState) -> dict[str, Any]:
        """Collect weather evidence via WeatherIntelligenceService; mark missing/NOTAM UNKNOWN."""
        origin = state.get("origin")
        dest = state.get("destination")
        evidence: dict[str, Any] = {
            "origin": {"icao": origin, "status": "UNKNOWN", "metar": None, "taf": None},
            "destination": {"icao": dest, "status": "UNKNOWN", "metar": None, "taf": None},
            "notam": {
                "status": "UNKNOWN",
                "reason": "No NOTAM provider configured; airport operational NOTAM status unavailable.",
            },
            "retrieved_at": _now_iso(),
        }
        prov: list[dict[str, Any]] = [
            {
                "source": "NOTAM",
                "category": "UNAVAILABLE",
                "detail": "NOTAM status UNKNOWN (no provider configured).",
            }
        ]
        errors: list[dict[str, Any]] = []

        if self.weather_service is None:
            prov.append(
                {
                    "source": "WeatherIntelligenceService",
                    "category": "UNAVAILABLE",
                    "detail": "Weather service not attached; observations remain UNKNOWN.",
                }
            )
            return {
                "weather_evidence": evidence,
                "provenance": prov,
                "timestamps": {"weather_at": _now_iso()},
            }

        for role, code in (("origin", origin), ("destination", dest)):
            if not code:
                continue
            try:
                summary = await self.weather_service.get_airport_weather(code)
                metar_dump = summary.metar.model_dump(mode="json") if summary.metar else None
                taf_dump = summary.taf.model_dump(mode="json") if summary.taf else None
                obs_ts = (
                    summary.metar.observation_time.isoformat()
                    if summary.metar and summary.metar.observation_time
                    else None
                )
                evidence[role] = {
                    "icao": summary.airport_ident,
                    "status": summary.status.upper() if summary.status else "UNKNOWN",
                    "freshness": summary.freshness.status.value if summary.freshness else "UNAVAILABLE",
                    "observation_time": obs_ts,
                    "metar": metar_dump,
                    "taf": taf_dump,
                    "message": summary.message,
                }
                prov.append(
                    {
                        "source": "aviationweather.gov",
                        "category": "WEATHER",
                        "detail": f"{code}:{evidence[role]['status']}",
                    }
                )
            except Exception as exc:
                evidence[role] = {
                    "icao": code,
                    "status": "UNKNOWN",
                    "metar": None,
                    "taf": None,
                    "error": type(exc).__name__,
                }
                errors.append(
                    {
                        "node": "weather_notam_agent",
                        "error": f"WEATHER_FETCH_FAILED:{code}",
                        "detail": type(exc).__name__,
                    }
                )

        return {
            "weather_evidence": evidence,
            "provenance": prov,
            "errors": errors,
            "timestamps": {"weather_at": _now_iso()},
        }

    async def alternate_planner_agent(self, state: SupervisorState) -> dict[str, Any]:
        """Reuse existing Phase 9 diversion candidate finder, suitability, and ranking."""
        snapshot = _build_snapshot(state)
        errors: list[dict[str, Any]] = []

        def _run_diversion_sync():
            raw = find_candidates(
                snapshot,
                self.airport_repo,
                radius_nm=self.policy.search_radius_nm,
                max_candidates=self.policy.max_candidates,
            )
            evaluated = [
                evaluate_candidate(
                    c,
                    snapshot,
                    reserve_minutes=self.policy.reserve_minutes,
                    weather_service=self.weather_service,
                )
                for c in raw
            ]
            ranked, rec_ident, rec_note = rank_candidates(evaluated, self.weights)
            used_fuel = any(c.fuel.status != "INSUFFICIENT_DATA" for c in ranked)
            prov_obj = collect_provenance(
                snapshot.data_origin,
                ranked,
                used_weather=self.weather_service is not None,
                used_fuel=used_fuel,
            )
            return raw, ranked, rec_ident, rec_note, prov_obj

        try:
            raw, ranked, rec_ident, rec_note, prov_obj = await asyncio.to_thread(
                _run_diversion_sync
            )
        except Exception as exc:
            errors.append(
                {
                    "node": "alternate_planner_agent",
                    "error": "ALTERNATE_EVALUATION_FAILED",
                    "detail": type(exc).__name__,
                }
            )
            return {
                "candidate_airports": [],
                "ranked_alternates": [],
                "errors": errors,
                "provenance": [
                    {
                        "source": "diversion_engine",
                        "category": "ERROR",
                        "detail": type(exc).__name__,
                    }
                ],
                "timestamps": {"alternate_at": _now_iso()},
            }

        raw_dicts = [
            {
                "ident": c.ident,
                "name": c.name,
                "distance_nm": c.distance_nm,
                "type": c.airport_type,
            }
            for c in raw
        ]
        ranked_dicts = [c.model_dump(mode="json") for c in ranked]
        prov_entries = [
            {
                "source": "diversion_engine",
                "category": "RANKING",
                "detail": f"evaluated={len(ranked)} recommended={rec_ident or 'NONE'} note={rec_note}",
            },
            {
                "source": "ourairports",
                "category": "AIRPORTS",
                "detail": f"origin={snapshot.data_origin} items={len(prov_obj) if isinstance(prov_obj, list) else 0}",
            },
        ]
        return {
            "candidate_airports": raw_dicts,
            "ranked_alternates": ranked_dicts,
            "provenance": prov_entries,
            "errors": errors,
            "timestamps": {"alternate_at": _now_iso()},
        }

    async def merge_investigation_results(self, state: SupervisorState) -> dict[str, Any]:
        """Merge parallel weather & alternate outputs without inventing a preferred alternate."""
        weather = state.get("weather_evidence") or {}
        ranked = state.get("ranked_alternates") or []
        insufficient_reasons: list[str] = []

        # Explicitly preserve missing weather & NOTAM evidence
        if (weather.get("notam") or {}).get("status", "UNKNOWN") == "UNKNOWN":
            insufficient_reasons.append("NOTAM status UNKNOWN")
        if (weather.get("destination") or {}).get("status", "UNKNOWN") == "UNKNOWN":
            insufficient_reasons.append("Destination weather UNKNOWN")

        # Hard deterministic suitability check — never promote unsuitable / INSUFFICIENT_DATA airports
        suitable = [
            c for c in ranked if str(c.get("suitability_status") or "").upper() == "SUITABLE"
        ]
        if not ranked:
            insufficient_reasons.append("No diversion candidates available")
            recommended = None
            status = "INSUFFICIENT_DATA"
        elif not suitable:
            insufficient_reasons.append("No candidate passed deterministic suitability constraints")
            recommended = None
            status = "INSUFFICIENT_DATA"
        else:
            recommended = suitable[0].get("ident")
            status = "READY_FOR_REVIEW"

        outcome = {
            "status": status,
            "recommended_alternate": recommended,
            "suitable_count": len(suitable),
            "total_candidates": len(ranked),
            "insufficient_evidence": insufficient_reasons,
            "notam_status": (weather.get("notam") or {}).get("status", "UNKNOWN"),
            "autonomous_execution": False,
        }
        return {
            "investigation_outcome": outcome,
            "selected_alternate": None,  # Strictly requires dispatcher authorization
            "approval_status": "PENDING_REVIEW",
            "workflow_status": "PENDING_APPROVAL",
            "execution_status": "NOT_EXECUTED",
            "timestamps": {"merged_at": _now_iso()},
        }

    async def human_approval_gate(self, state: SupervisorState) -> dict[str, Any]:
        """Pause the workflow using LangGraph's native interrupt() for human dispatcher review.

        No approval submission, resume handling, or route execution occurs in Phase 10H.2.
        """
        weather = state.get("weather_evidence") or {}
        ranked = state.get("ranked_alternates") or []
        outcome = state.get("investigation_outcome") or {}
        telem = state.get("aircraft_telemetry") or {}
        timestamps = state.get("timestamps") or {}

        candidates_summary = [
            {
                "ident": c.get("ident"),
                "name": c.get("name"),
                "distance_nm": c.get("distance_nm"),
                "suitability_status": c.get("suitability_status"),
                "score": c.get("overall_score"),
                "advantages": list(c.get("reasons") or []),
                "risks": list(c.get("hard_failures") or c.get("warnings") or []),
                "runway_status": c.get("runway_status", "UNKNOWN"),
                "fuel_status": (c.get("fuel") or {}).get("status", "UNKNOWN"),
                "weather_status": (c.get("weather") or {}).get("status", "UNKNOWN"),
            }
            for c in ranked
        ]

        unknown_facts = list(outcome.get("insufficient_evidence") or [])
        if "NOTAM status UNKNOWN" not in unknown_facts:
            unknown_facts.append("NOTAM status UNKNOWN (no NOTAM provider configured)")
        unknown_facts.extend(
            [
                "ILS availability: UNKNOWN unless verified from authoritative source",
                "Real-time runway surface/closure status: UNKNOWN",
                "Airport fuel service availability: UNKNOWN",
            ]
        )

        review_request: dict[str, Any] = {
            "workflow_id": state.get("workflow_id"),
            "source_event_id": state.get("source_event_id"),
            "aircraft_id": state.get("aircraft_id"),
            "callsign": state.get("callsign") or telem.get("callsign"),
            "simulation_run_id": state.get("simulation_run_id"),
            "origin": state.get("origin"),
            "destination": state.get("destination"),
            "aircraft_state": telem,
            "fuel_state": state.get("fuel_state") or {},
            "trigger_category": state.get("event_category"),
            "trigger_severity": state.get("event_severity"),
            "trigger_explanation": state.get("triage_reason"),
            "data_origin": state.get("data_origin"),
            "weather_findings": weather,
            "alternate_candidates": candidates_summary,
            "recommended_alternate": outcome.get("recommended_alternate"),
            "investigation_status": outcome.get("status", "INSUFFICIENT_DATA"),
            "unknown_or_unavailable": unknown_facts,
            "provenance": list(state.get("provenance") or []),
            "timestamps": timestamps,
            "errors": list(state.get("errors") or []),
            "warning": (
                "DECISION SUPPORT ONLY — NOT certified operational aviation guidance. "
                "Human dispatcher review and authorization are required. "
                "No route change has been executed."
            ),
        }

        # Native LangGraph durable interrupt — persists full checkpoint and halts execution here
        decision = interrupt(review_request)

        # Executed when resumed via Command(resume=dispatcher_decision) in Phase 10H.3
        dec = decision if isinstance(decision, dict) else {"raw": decision}
        action = str(dec.get("action") or "").upper()
        action_to_status = {
            "APPROVE": "APPROVED",
            "MODIFY": "MODIFIED",
            "REJECT": "REJECTED",
            "HOLD": "HELD",
        }
        resulting_status = action_to_status.get(action, "REJECTED")
        selected = (
            dec.get("selected_alternate")
            if action in ("APPROVE", "MODIFY")
            else None
        )
        return {
            "pending_approval_payload": review_request,
            "dispatcher_decision": dec,
            "selected_alternate": selected,
            "approval_status": resulting_status,
            "workflow_status": resulting_status,
            "execution_status": "NOT_EXECUTED",  # Execution requires separate explicit API call
            "timestamps": {"decision_at": _now_iso()},
        }
