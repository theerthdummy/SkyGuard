"""Typed LangGraph state schema & reducers for SkyGuard Phase 10G.2."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def _merge_dicts(
    left: dict[str, Any] | None, right: dict[str, Any] | None
) -> dict[str, Any]:
    """Non-destructive shallow dict merge for parallel branches."""
    merged: dict[str, Any] = dict(left or {})
    if right:
        merged.update(right)
    return merged


def _merge_lists_append(
    left: list[dict[str, Any]] | None, right: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Append-only list reducer for errors/events emitted by parallel nodes."""
    return list(left or []) + list(right or [])


def _merge_provenance(
    left: list[dict[str, Any]] | None, right: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Append provenance records while deduplicating exact (source, category, detail)."""
    out = list(left or [])
    seen = {
        (item.get("source"), item.get("category"), item.get("detail"))
        for item in out
        if isinstance(item, dict)
    }
    for item in right or []:
        if not isinstance(item, dict):
            continue
        key = (item.get("source"), item.get("category"), item.get("detail"))
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


class SupervisorState(TypedDict, total=False):
    # --- Immutable event & run identity ---
    workflow_id: str
    simulation_run_id: str | None
    expected_run_id: str | None
    aircraft_id: str
    callsign: str | None
    source_event_id: str
    event_category: str
    event_severity: str
    event_status: str
    data_origin: str  # REAL | SIMULATED | SYSTEM

    # --- Mutable context & routing ---
    aircraft_telemetry: dict[str, Any]
    destination: str | None
    origin: str | None
    fuel_state: dict[str, Any]
    triage_decision: str  # INVESTIGATE | END_NOMINAL | END_REJECTED_STALE | END_DUPLICATE
    triage_reason: str

    # --- Parallel investigation branches ---
    weather_evidence: dict[str, Any]
    candidate_airports: list[dict[str, Any]]
    ranked_alternates: list[dict[str, Any]]

    # --- Merged investigation outcome (read-only; no autonomous execution) ---
    workflow_status: str  # RUNNING | PENDING_APPROVAL | COMPLETED | FAILED | STALE
    investigation_outcome: dict[str, Any]
    pending_approval_payload: dict[str, Any] | None
    selected_alternate: str | None
    dispatcher_decision: dict[str, Any] | None
    approval_status: str  # NOT_REQUIRED | PENDING_REVIEW | APPROVED | REJECTED | MODIFICATION_REQUESTED
    execution_status: str  # NOT_EXECUTED

    # --- Parallel-safe reducers ---
    provenance: Annotated[list[dict[str, Any]], _merge_provenance]
    errors: Annotated[list[dict[str, Any]], _merge_lists_append]
    timestamps: Annotated[dict[str, Any], _merge_dicts]
    _seen_event_ids: Annotated[list[str], operator.add]
