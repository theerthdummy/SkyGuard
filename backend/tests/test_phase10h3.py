"""Phase 10H.3 tests for dispatcher decision, Command(resume=...), audit & execution."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.agentic.audit_repository import AgenticAuditRepository
from app.agentic.nodes import SupervisorNodes
from app.agentic.service import (
    AgenticSupervisorService,
    DecisionValidationError,
    WorkflowConflictError,
    WorkflowNotFoundError,
)
from app.database.airport_db_repository import AirportDBRepository


def _make_sim_manager(sim_id: str = "sim-1", aircraft_id: str = "SG302", run_id: str = "run-1"):
    ac = MagicMock()
    ac.aircraft_id = aircraft_id
    ac.destination_icao = "VIDP"
    ac.distance_remaining_nm = 120.0
    ac.heading_deg = 350.0

    inst = MagicMock()
    inst.run_id = run_id
    inst.aircraft = {aircraft_id: ac}

    mgr = MagicMock()
    mgr.get.side_effect = lambda sid: inst if sid == sim_id else None

    def _divert(simulation_id, aircraft_id, destination_ident, reason=None):
        if simulation_id != sim_id or aircraft_id not in inst.aircraft:
            return None
        ac.destination_icao = destination_ident
        return ac

    mgr.divert_aircraft.side_effect = _divert
    return mgr, inst, ac


def _make_service(tmp_path: Path, run_id_ref: list[str] | None = None) -> AgenticSupervisorService:
    audit = AgenticAuditRepository(db_path=tmp_path / "audit.db")
    provider = (lambda _aid: run_id_ref[0]) if run_id_ref is not None else None
    return AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None),
        audit_repo=audit,
        current_run_id_provider=provider,
    )


def _qualifying_event(event_id: str = "sev-10h3-1", run_id: str = "run-1", aircraft_id: str = "SG302") -> dict:
    return {
        "source_event_id": event_id,
        "simulation_run_id": run_id,
        "expected_run_id": run_id,
        "aircraft_id": aircraft_id,
        "callsign": aircraft_id,
        "event_category": "FUEL_CRITICAL",
        "event_severity": "CRITICAL",
        "event_status": "OPEN",
        "data_origin": "SIMULATED",
        "origin": "VOHS",
        "destination": "VIDP",
        "aircraft_telemetry": {
            "simulation_id": "sim-1",
            "latitude": 17.24,
            "longitude": 78.43,
            "altitude_ft": 25000.0,
            "groundspeed_kts": 420.0,
            "heading_deg": 10.0,
            "flight_phase": "CRUISE",
        },
        "fuel_state": {
            "fuel_capacity_kg": 19000.0,
            "fuel_remaining_kg": 1800.0,
            "fuel_flow_kg_per_hour": 2400.0,
        },
    }


def _first_candidate(ws: dict) -> str:
    cands = ws.get("ranked_alternates") or []
    assert len(cands) >= 2, "Expected at least 2 real OurAirports candidates near VOHS"
    return cands[0]["ident"]


def test_approve_modify_execute_and_duplicate_guards(tmp_path: Path) -> None:
    run_ref = ["run-1"]
    svc = _make_service(tmp_path, run_ref)
    mgr, inst, ac = _make_sim_manager(run_id="run-1")

    ws = asyncio.run(svc.process_event(_qualifying_event("sev-a1"), thread_id="wf-a1"))
    assert ws["workflow_status"] == "PENDING_APPROVAL"
    alt0 = _first_candidate(ws)
    alt1 = ws["ranked_alternates"][1]["ident"]

    # Execution BEFORE approval rejected
    with pytest.raises(WorkflowConflictError):
        asyncio.run(svc.execute_diversion("wf-a1", mgr))

    # MODIFY requires reason
    with pytest.raises(DecisionValidationError):
        asyncio.run(svc.submit_decision("wf-a1", action="MODIFY", actor="op-1", selected_alternate=alt1, reason=""))

    # Invalid candidate not in workflow rejected
    with pytest.raises(DecisionValidationError):
        asyncio.run(svc.submit_decision("wf-a1", action="MODIFY", actor="op-1", selected_alternate="ZZZZ", reason="bad"))

    # Valid MODIFY resumes graph and preserves selected alternate
    mod = asyncio.run(
        svc.submit_decision(
            "wf-a1",
            action="MODIFY",
            actor="op-1",
            selected_alternate=alt1,
            reason="Prefer secondary alternate for test",
            simulation_run_id="run-1",
            source_event_id="sev-a1",
        )
    )
    assert mod["workflow_status"] == "MODIFIED"
    assert mod["selected_alternate"] == alt1
    assert mod["is_interrupted"] is False
    assert mod["execution_status"] == "NOT_EXECUTED"

    # Duplicate decision rejected
    with pytest.raises(WorkflowConflictError):
        asyncio.run(svc.submit_decision("wf-a1", action="APPROVE", actor="op-1", selected_alternate=alt0))

    # Separate explicit execution calls SimulationManager.divert_aircraft
    exec_res = asyncio.run(svc.execute_diversion("wf-a1", mgr, actor="op-1"))
    assert exec_res["executed"] is True
    assert exec_res["new_destination"] == alt1
    assert ac.destination_icao == alt1
    mgr.divert_aircraft.assert_called_once()

    # Duplicate execution rejected
    with pytest.raises(WorkflowConflictError):
        asyncio.run(svc.execute_diversion("wf-a1", mgr, actor="op-1"))

    # Audit history persisted append-only
    hist = svc.get_history("wf-a1")
    actions = [h["action"] for h in hist]
    assert actions == ["WORKFLOW_CREATED", "MODIFY", "EXECUTE_DIVERSION"]


def test_reject_hold_stale_run_and_aircraft_removal(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    mgr, inst, ac = _make_sim_manager(run_id="run-1")

    # REJECT path
    ws_r = asyncio.run(svc.process_event(_qualifying_event("sev-r1"), thread_id="wf-r1"))
    with pytest.raises(DecisionValidationError):
        asyncio.run(svc.submit_decision("wf-r1", action="REJECT", actor="op-1", reason=""))
    dec_r = asyncio.run(svc.submit_decision("wf-r1", action="REJECT", actor="op-1", reason="Continue monitoring"))
    assert dec_r["workflow_status"] == "REJECTED"
    with pytest.raises(WorkflowConflictError):
        asyncio.run(svc.execute_diversion("wf-r1", mgr))

    # HOLD path
    asyncio.run(svc.process_event(_qualifying_event("sev-h1"), thread_id="wf-h1"))
    with pytest.raises(DecisionValidationError):
        asyncio.run(svc.submit_decision("wf-h1", action="HOLD", actor="op-1", reason=""))
    dec_h = asyncio.run(svc.submit_decision("wf-h1", action="HOLD", actor="op-1", reason="Await wx update"))
    assert dec_h["workflow_status"] == "HELD"
    with pytest.raises(WorkflowConflictError):
        asyncio.run(svc.execute_diversion("wf-h1", mgr))

    # Reset simulation between approval and execution -> REJECTED!
    ws_s = asyncio.run(svc.process_event(_qualifying_event("sev-s1"), thread_id="wf-s1"))
    alt = _first_candidate(ws_s)
    asyncio.run(svc.submit_decision("wf-s1", action="APPROVE", actor="op-1", selected_alternate=alt))
    inst.run_id = "run-AFTER-RESET"
    with pytest.raises(WorkflowConflictError):
        asyncio.run(svc.execute_diversion("wf-s1", mgr))

    # Aircraft removed between approval and execution -> 404/NotFound!
    inst.run_id = "run-1"
    del inst.aircraft["SG302"]
    with pytest.raises(WorkflowNotFoundError):
        asyncio.run(svc.execute_diversion("wf-s1", mgr))

    # Audit log recorded the rejected stale execution
    assert any(h["action"] == "EXECUTE_REJECTED_STALE" for h in svc.get_history("wf-s1"))


def test_concurrent_resume_allows_only_one(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    ws = asyncio.run(svc.process_event(_qualifying_event("sev-c1"), thread_id="wf-c1"))
    alt = _first_candidate(ws)

    async def _race():
        return await asyncio.gather(
            svc.submit_decision("wf-c1", action="APPROVE", actor="op-1", selected_alternate=alt),
            svc.submit_decision("wf-c1", action="APPROVE", actor="op-2", selected_alternate=alt),
            return_exceptions=True,
        )

    results = asyncio.run(_race())
    successes = [r for r in results if isinstance(r, dict)]
    conflicts = [r for r in results if isinstance(r, WorkflowConflictError)]
    assert len(successes) == 1
    assert len(conflicts) == 1
