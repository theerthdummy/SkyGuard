"""LangGraph supervisor service (Phase 10H.2 interrupt + Phase 10H.3 resume & execute)."""

from __future__ import annotations

import asyncio
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from langgraph.types import Command

from app.agentic.audit_repository import AgenticAuditRepository
from app.agentic.checkpointer import CheckpointerProvider, InMemoryCheckpointerProvider
from app.agentic.graph import build_supervisor_graph
from app.agentic.nodes import SupervisorNodes
from app.agentic.state import SupervisorState

VALID_ACTIONS = ("APPROVE", "MODIFY", "REJECT", "HOLD")


class WorkflowNotFoundError(LookupError):
    """Raised when a workflow thread_id does not exist in the checkpointer."""


class WorkflowConflictError(ValueError):
    """Raised for invalid lifecycle transitions, stale run_id, or duplicate actions."""


class DecisionValidationError(ValueError):
    """Raised when dispatcher decision input fails validation rules."""


def _extract_interrupt_payload(snapshot: Any) -> dict[str, Any] | None:
    tasks = getattr(snapshot, "tasks", None) or ()
    for task in tasks:
        ints = getattr(task, "interrupts", None) or ()
        for intr in ints:
            val = getattr(intr, "value", intr)
            return val if isinstance(val, dict) else {"value": val}
    top_ints = getattr(snapshot, "interrupts", None) or ()
    for intr in top_ints:
        val = getattr(intr, "value", intr)
        return val if isinstance(val, dict) else {"value": val}
    return None


def _derive_status(values: dict[str, Any], is_interrupted: bool) -> str:
    if is_interrupted:
        return "PENDING_APPROVAL"
    ws = values.get("workflow_status")
    if ws in ("APPROVED", "MODIFIED", "REJECTED", "HELD", "EXECUTED", "FAILED", "STALE"):
        return str(ws)
    td = values.get("triage_decision")
    if td == "END_REJECTED_STALE":
        return "STALE"
    if td == "END_ERROR":
        return "FAILED"
    return "COMPLETED"


class AgenticSupervisorService:
    """Thread-safe LangGraph supervisor with durable interrupt, resume & audited execution."""

    def __init__(
        self,
        *,
        nodes: SupervisorNodes | None = None,
        checkpointer_provider: CheckpointerProvider | None = None,
        audit_repo: AgenticAuditRepository | None = None,
        current_run_id_provider: Callable[[str], str | None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._thread_locks: dict[str, asyncio.Lock] = {}
        self.checkpointer_provider = checkpointer_provider or InMemoryCheckpointerProvider()
        self.audit_repo = audit_repo
        self.nodes = nodes or SupervisorNodes()
        self.graph = build_supervisor_graph(
            nodes=self.nodes,
            checkpointer_provider=self.checkpointer_provider,
        )
        self.current_run_id_provider = current_run_id_provider
        self._event_to_workflow: dict[str, str] = {}
        self._results: dict[str, dict[str, Any]] = {}

    def _get_thread_lock(self, thread_id: str) -> asyncio.Lock:
        with self._lock:
            lock = self._thread_locks.get(thread_id)
            if lock is None:
                lock = asyncio.Lock()
                self._thread_locks[thread_id] = lock
            return lock

    async def process_event(
        self,
        event_input: dict[str, Any],
        *,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        source_event_id = str(event_input.get("source_event_id") or "").strip()
        aircraft_id = str(event_input.get("aircraft_id") or "").strip()

        with self._lock:
            if source_event_id and source_event_id in self._event_to_workflow:
                existing_wf = self._event_to_workflow[source_event_id]
                prev = dict(self._results.get(existing_wf) or {})
                prev["triage_decision"] = "END_DUPLICATE"
                prev["triage_reason"] = (
                    f"Duplicate source_event_id '{source_event_id}' ignored; "
                    f"existing workflow '{existing_wf}' preserved."
                )
                return prev
            wf_id = thread_id or f"wf-{uuid.uuid4().hex[:12]}"

        expected_run_id = event_input.get("expected_run_id")
        if expected_run_id is None and self.current_run_id_provider is not None and aircraft_id:
            expected_run_id = self.current_run_id_provider(aircraft_id)

        initial_state: SupervisorState = {
            "workflow_id": wf_id,
            "simulation_run_id": event_input.get("simulation_run_id"),
            "expected_run_id": expected_run_id,
            "aircraft_id": aircraft_id,
            "callsign": event_input.get("callsign"),
            "source_event_id": source_event_id,
            "event_category": str(event_input.get("event_category") or ""),
            "event_severity": str(event_input.get("event_severity") or "INFO"),
            "event_status": str(event_input.get("event_status") or "OPEN"),
            "data_origin": str(event_input.get("data_origin") or "SIMULATED"),
            "aircraft_telemetry": dict(event_input.get("aircraft_telemetry") or {}),
            "origin": event_input.get("origin"),
            "destination": event_input.get("destination"),
            "fuel_state": dict(event_input.get("fuel_state") or {}),
            "workflow_status": "RUNNING",
            "execution_status": "NOT_EXECUTED",
            "approval_status": "NOT_REQUIRED",
            "provenance": [],
            "errors": [],
            "timestamps": {"created_at": datetime.now(tz=timezone.utc).isoformat()},
            "_seen_event_ids": [],
        }

        config = {"configurable": {"thread_id": wf_id}}
        async with self._get_thread_lock(wf_id):
            try:
                raw_result = await self.graph.ainvoke(initial_state, config=config)
                snap = await self.graph.aget_state(config)
                interrupt_payload = _extract_interrupt_payload(snap)
                is_interrupted = interrupt_payload is not None
                final_state = dict(raw_result)
                final_state["workflow_status"] = _derive_status(final_state, is_interrupted)
                final_state["is_interrupted"] = is_interrupted
                final_state["pending_approval_payload"] = interrupt_payload
                if is_interrupted:
                    final_state["approval_status"] = "PENDING_REVIEW"
                    final_state["execution_status"] = "NOT_EXECUTED"
            except Exception as exc:
                final_state = {
                    **initial_state,
                    "workflow_status": "FAILED",
                    "is_interrupted": False,
                    "triage_decision": "END_ERROR",
                    "triage_reason": f"Graph execution error captured: {type(exc).__name__}",
                    "errors": [
                        {
                            "node": "supervisor_service",
                            "error": "GRAPH_EXECUTION_ERROR",
                            "detail": type(exc).__name__,
                        }
                    ],
                    "execution_status": "NOT_EXECUTED",
                }

        with self._lock:
            if source_event_id:
                self._event_to_workflow[source_event_id] = wf_id
            self._results[wf_id] = dict(final_state)

        if self.audit_repo is not None:
            self.audit_repo.append_audit(
                thread_id=wf_id,
                source_event_id=source_event_id,
                aircraft_id=aircraft_id,
                simulation_run_id=event_input.get("simulation_run_id"),
                action="WORKFLOW_CREATED",
                actor="SYSTEM",
                previous_status="NONE",
                resulting_status=final_state["workflow_status"],
                reason=final_state.get("triage_reason"),
            )

        return dict(final_state)

    async def aget_workflow_state(self, thread_id: str) -> dict[str, Any] | None:
        config = {"configurable": {"thread_id": thread_id}}
        snap = await self.graph.aget_state(config)
        values = dict(getattr(snap, "values", None) or {})
        if not values:
            return None
        interrupt_payload = _extract_interrupt_payload(snap)
        is_interrupted = interrupt_payload is not None
        status = _derive_status(values, is_interrupted)

        exec_status = values.get("execution_status", "NOT_EXECUTED")
        exec_rec = self.audit_repo.get_execution_record(thread_id) if self.audit_repo else None
        if exec_rec and exec_rec.get("status") == "EXECUTED":
            exec_status = "EXECUTED"

        return {
            "thread_id": thread_id,
            "workflow_id": values.get("workflow_id") or thread_id,
            "workflow_status": status,
            "is_interrupted": is_interrupted,
            "next_nodes": list(getattr(snap, "next", None) or ()),
            "source_event_id": values.get("source_event_id"),
            "aircraft_id": values.get("aircraft_id"),
            "simulation_run_id": values.get("simulation_run_id"),
            "origin": values.get("origin"),
            "destination": values.get("destination"),
            "aircraft_telemetry": values.get("aircraft_telemetry") or {},
            "event_category": values.get("event_category"),
            "event_severity": values.get("event_severity"),
            "triage_decision": values.get("triage_decision"),
            "approval_status": "PENDING_REVIEW" if is_interrupted else values.get("approval_status"),
            "selected_alternate": values.get("selected_alternate"),
            "dispatcher_decision": values.get("dispatcher_decision"),
            "execution_status": exec_status,
            "investigation_outcome": values.get("investigation_outcome"),
            "weather_evidence": values.get("weather_evidence"),
            "ranked_alternates": values.get("ranked_alternates") or [],
            "provenance": values.get("provenance") or [],
            "errors": values.get("errors") or [],
            "timestamps": values.get("timestamps") or {},
            "pending_approval_payload": interrupt_payload,
        }

    async def aget_pending_approval(self, thread_id: str) -> tuple[str, dict[str, Any] | None]:
        ws = await self.aget_workflow_state(thread_id)
        if ws is None:
            return "missing", None
        if not ws["is_interrupted"] or ws["pending_approval_payload"] is None:
            return "not_pending", None
        return "pending", ws["pending_approval_payload"]

    async def submit_decision(
        self,
        thread_id: str,
        *,
        action: str,
        actor: str,
        selected_alternate: str | None = None,
        reason: str | None = None,
        simulation_run_id: str | None = None,
        source_event_id: str | None = None,
        current_run_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate dispatcher decision and resume exact paused graph via Command(resume=...)."""
        act = (action or "").strip().upper()
        if act not in VALID_ACTIONS:
            raise DecisionValidationError(f"Unsupported action '{action}'. Must be one of {VALID_ACTIONS}.")
        actor_clean = (actor or "").strip()
        if not actor_clean:
            raise DecisionValidationError("Dispatcher actor identifier is required.")
        reason_clean = (reason or "").strip() or None

        async with self._get_thread_lock(thread_id):
            ws = await self.aget_workflow_state(thread_id)
            if ws is None:
                raise WorkflowNotFoundError(f"Workflow '{thread_id}' not found.")
            if not ws["is_interrupted"]:
                raise WorkflowConflictError(
                    f"Workflow '{thread_id}' is not paused at approval gate (status: {ws['workflow_status']})."
                )

            # Identity & stale run checks
            if source_event_id and ws["source_event_id"] and source_event_id != ws["source_event_id"]:
                raise WorkflowConflictError("source_event_id does not match persisted workflow.")
            persisted_run = ws["simulation_run_id"]
            if simulation_run_id and persisted_run and simulation_run_id != persisted_run:
                raise WorkflowConflictError(
                    f"Stale simulation_run_id '{simulation_run_id}' (persisted: '{persisted_run}')."
                )
            live_run = current_run_id
            if live_run is None and self.current_run_id_provider and ws["aircraft_id"]:
                live_run = self.current_run_id_provider(ws["aircraft_id"])
            if live_run is not None and persisted_run is not None and live_run != persisted_run:
                raise WorkflowConflictError(
                    f"Stale workflow: simulation reset (workflow run='{persisted_run}', live run='{live_run}')."
                )

            # Validate action-specific rules & candidate membership against PERSISTED state
            valid_idents = {
                str(c.get("ident") or "").upper()
                for c in (ws["ranked_alternates"] or [])
                if c.get("ident")
            }
            chosen = (selected_alternate or "").strip().upper() or None

            if act == "APPROVE":
                if not chosen:
                    chosen = (ws.get("investigation_outcome") or {}).get("recommended_alternate")
                    chosen = chosen.upper() if chosen else None
                if not chosen or chosen not in valid_idents:
                    raise DecisionValidationError(
                        "APPROVE requires a valid alternate airport from the persisted workflow investigation."
                    )
            elif act == "MODIFY":
                if not chosen or chosen not in valid_idents:
                    raise DecisionValidationError(
                        "MODIFY requires a valid alternate airport belonging to this workflow's candidates."
                    )
                if not reason_clean:
                    raise DecisionValidationError("MODIFY requires a non-empty explanation reason.")
            elif act in ("REJECT", "HOLD"):
                chosen = None
                if not reason_clean:
                    raise DecisionValidationError(f"{act} requires a non-empty reason.")

            now_iso = datetime.now(tz=timezone.utc).isoformat()
            decision_record = {
                "thread_id": thread_id,
                "source_event_id": ws["source_event_id"],
                "simulation_run_id": persisted_run,
                "actor": actor_clean,
                "action": act,
                "selected_alternate": chosen,
                "reason": reason_clean,
                "submitted_at": now_iso,
            }

            config = {"configurable": {"thread_id": thread_id}}
            raw = await self.graph.ainvoke(Command(resume=decision_record), config=config)
            snap = await self.graph.aget_state(config)
            still_interrupted = _extract_interrupt_payload(snap) is not None
            updated = dict(raw)
            new_status = _derive_status(updated, still_interrupted)

            if self.audit_repo is not None:
                self.audit_repo.append_audit(
                    thread_id=thread_id,
                    source_event_id=ws["source_event_id"],
                    aircraft_id=ws["aircraft_id"],
                    simulation_run_id=persisted_run,
                    action=act,
                    selected_alternate=chosen,
                    reason=reason_clean,
                    actor=actor_clean,
                    previous_status=ws["workflow_status"],
                    resulting_status=new_status,
                )

            with self._lock:
                self._results[thread_id] = dict(updated)

            return await self.aget_workflow_state(thread_id)

    async def execute_diversion(
        self,
        thread_id: str,
        sim_manager: Any,
        *,
        actor: str = "operator-local",
    ) -> dict[str, Any]:
        """Execute ONLY an already-approved (APPROVE/MODIFY) workflow via SimulationManager."""
        async with self._get_thread_lock(thread_id):
            ws = await self.aget_workflow_state(thread_id)
            if ws is None:
                raise WorkflowNotFoundError(f"Workflow '{thread_id}' not found.")

            status = ws["workflow_status"]
            if status not in ("APPROVED", "MODIFIED"):
                raise WorkflowConflictError(
                    f"Only APPROVED or MODIFIED workflows may be executed (current status: {status})."
                )
            if ws["execution_status"] == "EXECUTED":
                raise WorkflowConflictError(f"Workflow '{thread_id}' has already been executed.")

            chosen = (ws.get("selected_alternate") or "").upper()
            valid_idents = {
                str(c.get("ident") or "").upper()
                for c in (ws["ranked_alternates"] or [])
                if c.get("ident")
            }
            if not chosen or chosen not in valid_idents:
                raise WorkflowConflictError(
                    "Selected alternate is missing or not in persisted workflow candidates."
                )

            telem = ws.get("aircraft_telemetry") or {}
            sim_id = telem.get("simulation_id")
            if not sim_id:
                raise WorkflowConflictError("Workflow is missing simulation_id for execution.")

            inst = sim_manager.get(sim_id)
            if inst is None:
                raise WorkflowNotFoundError(f"Simulation '{sim_id}' not found.")

            # Re-verify live run_id immediately before mutating aircraft route
            persisted_run = ws.get("simulation_run_id")
            if persisted_run and inst.run_id != persisted_run:
                msg = (
                    f"Stale execution rejected: workflow belongs to run '{persisted_run}', "
                    f"current simulation run is '{inst.run_id}'."
                )
                if self.audit_repo is not None:
                    self.audit_repo.append_audit(
                        thread_id=thread_id,
                        source_event_id=ws["source_event_id"],
                        aircraft_id=ws["aircraft_id"],
                        simulation_run_id=persisted_run,
                        action="EXECUTE_REJECTED_STALE",
                        selected_alternate=chosen,
                        reason=msg,
                        actor=actor,
                        previous_status=status,
                        resulting_status=status,
                        execution_outcome="REJECTED_STALE_RUN",
                        failure_explanation=msg,
                    )
                raise WorkflowConflictError(msg)

            aircraft_id = ws["aircraft_id"]
            if aircraft_id not in inst.aircraft:
                msg = f"Aircraft '{aircraft_id}' no longer exists in simulation '{sim_id}'."
                if self.audit_repo is not None:
                    self.audit_repo.append_audit(
                        thread_id=thread_id,
                        source_event_id=ws["source_event_id"],
                        aircraft_id=aircraft_id,
                        simulation_run_id=persisted_run,
                        action="EXECUTE_FAILED",
                        selected_alternate=chosen,
                        reason=msg,
                        actor=actor,
                        previous_status=status,
                        resulting_status=status,
                        execution_outcome="FAILED",
                        failure_explanation=msg,
                    )
                raise WorkflowNotFoundError(msg)

            dec = ws.get("dispatcher_decision") or {}
            reason = dec.get("reason") or f"LangGraph {status} diversion executed ({thread_id})"

            ac = sim_manager.divert_aircraft(
                simulation_id=sim_id,
                aircraft_id=aircraft_id,
                destination_ident=chosen,
                reason=reason,
            )
            if ac is None:
                msg = f"SimulationManager could not divert '{aircraft_id}' to '{chosen}'."
                if self.audit_repo is not None:
                    self.audit_repo.append_audit(
                        thread_id=thread_id,
                        source_event_id=ws["source_event_id"],
                        aircraft_id=aircraft_id,
                        simulation_run_id=persisted_run,
                        action="EXECUTE_FAILED",
                        selected_alternate=chosen,
                        reason=msg,
                        actor=actor,
                        previous_status=status,
                        resulting_status=status,
                        execution_outcome="FAILED",
                        failure_explanation=msg,
                    )
                raise WorkflowConflictError(msg)

            result = {
                "executed": True,
                "thread_id": thread_id,
                "simulation_id": sim_id,
                "run_id": inst.run_id,
                "aircraft_id": ac.aircraft_id,
                "new_destination": ac.destination_icao,
                "distance_remaining_nm": ac.distance_remaining_nm,
                "heading_deg": ac.heading_deg,
                "execution_status": "EXECUTED",
            }
            if self.audit_repo is not None:
                self.audit_repo.save_execution_record(
                    thread_id=thread_id,
                    status="EXECUTED",
                    selected_alternate=chosen,
                    simulation_id=sim_id,
                    simulation_run_id=inst.run_id,
                    execution_result_json=json.dumps(result),
                )
                self.audit_repo.append_audit(
                    thread_id=thread_id,
                    source_event_id=ws["source_event_id"],
                    aircraft_id=ac.aircraft_id,
                    simulation_run_id=inst.run_id,
                    action="EXECUTE_DIVERSION",
                    selected_alternate=chosen,
                    reason=reason,
                    actor=actor,
                    previous_status=status,
                    resulting_status=status,
                    execution_outcome="EXECUTED",
                )
            return result

    def get_history(self, thread_id: str) -> list[dict[str, Any]]:
        if self.audit_repo is None:
            return []
        return self.audit_repo.get_history(thread_id)

    async def alist_workflows(self) -> list[dict[str, Any]]:
        with self._lock:
            ids = set(self._results.keys())
        if self.audit_repo is not None:
            ids.update(self.audit_repo.list_known_thread_ids())

        items: list[dict[str, Any]] = []
        for tid in sorted(ids):
            ws = await self.aget_workflow_state(tid)
            if ws is not None:
                items.append(
                    {
                        "thread_id": ws["thread_id"],
                        "workflow_id": ws["workflow_id"],
                        "workflow_status": ws["workflow_status"],
                        "is_interrupted": ws["is_interrupted"],
                        "aircraft_id": ws["aircraft_id"],
                        "source_event_id": ws["source_event_id"],
                        "event_category": ws["event_category"],
                        "event_severity": ws["event_severity"],
                        "selected_alternate": ws["selected_alternate"],
                        "execution_status": ws["execution_status"],
                    }
                )
        return items

    def get_workflow_result(self, workflow_id: str) -> dict[str, Any] | None:
        with self._lock:
            res = self._results.get(workflow_id)
            return dict(res) if res is not None else None

    def status_summary(self) -> dict[str, Any]:
        with self._lock:
            count = len(self._results)
        cp_status = self.checkpointer_provider.status()
        return {
            "provider": cp_status.get("provider"),
            "durable": cp_status.get("durable", False),
            "available": cp_status.get("available", False),
            "tracked_workflows": count,
            "human_approval_interrupt": "enabled",
            "approval_resume_implemented": True,
            "autonomous_execution": False,
        }
