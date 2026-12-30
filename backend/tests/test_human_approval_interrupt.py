"""Phase 10H.2 tests for native LangGraph human-in-the-loop interrupt() & APIs."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from app.agentic.checkpointer import InMemoryCheckpointerProvider
from app.agentic.nodes import SupervisorNodes
from app.agentic.service import AgenticSupervisorService
from app.database.airport_db_repository import AirportDBRepository
from app.main import app


def _event(**overrides) -> dict:
    base = {
        "source_event_id": "sev-hitl-1",
        "simulation_run_id": "run-hitl-1",
        "expected_run_id": "run-hitl-1",
        "aircraft_id": "SG302",
        "callsign": "SG302",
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
    base.update(overrides)
    return base


def test_nominal_event_does_not_interrupt() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None)
    )
    res = asyncio.run(
        svc.process_event(
            _event(source_event_id="sev-nom-h", event_category="ROUTE_MISSING", event_severity="INFO"),
            thread_id="wf-nom-h",
        )
    )
    assert res["triage_decision"] == "END_NOMINAL"
    assert res["is_interrupted"] is False
    assert res["workflow_status"] == "COMPLETED"
    assert res["pending_approval_payload"] is None

    kind, payload = asyncio.run(svc.aget_pending_approval("wf-nom-h"))
    assert kind == "not_pending"
    assert payload is None


def test_qualifying_event_pauses_at_native_interrupt_with_full_payload() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None)
    )
    res = asyncio.run(svc.process_event(_event(source_event_id="sev-q-h"), thread_id="wf-q-h"))

    assert res["triage_decision"] == "INVESTIGATE"
    assert res["is_interrupted"] is True
    assert res["workflow_status"] == "PENDING_APPROVAL"
    assert res["workflow_status"] != "COMPLETED"
    assert res["execution_status"] == "NOT_EXECUTED"
    assert res["selected_alternate"] is None

    payload = res["pending_approval_payload"]
    assert payload is not None
    for key in (
        "workflow_id",
        "source_event_id",
        "aircraft_id",
        "callsign",
        "simulation_run_id",
        "origin",
        "destination",
        "aircraft_state",
        "trigger_category",
        "trigger_severity",
        "trigger_explanation",
        "weather_findings",
        "alternate_candidates",
        "unknown_or_unavailable",
        "provenance",
        "timestamps",
        "errors",
        "warning",
    ):
        assert key in payload

    assert "NOT certified operational" in payload["warning"]
    assert any("NOTAM" in u for u in payload["unknown_or_unavailable"])

    kind, retrieved = asyncio.run(svc.aget_pending_approval("wf-q-h"))
    assert kind == "pending"
    assert retrieved["source_event_id"] == "sev-q-h"


def test_thread_isolation_dedup_stale_and_investigation_failure() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None),
        checkpointer_provider=InMemoryCheckpointerProvider(),
    )
    r1 = asyncio.run(
        svc.process_event(_event(source_event_id="sev-t1", aircraft_id="SG101"), thread_id="wf-t1")
    )
    r2 = asyncio.run(
        svc.process_event(_event(source_event_id="sev-t2", aircraft_id="SG202"), thread_id="wf-t2")
    )
    assert r1["workflow_status"] == "PENDING_APPROVAL"
    assert r2["workflow_status"] == "PENDING_APPROVAL"
    assert asyncio.run(svc.aget_workflow_state("wf-t1"))["aircraft_id"] == "SG101"
    assert asyncio.run(svc.aget_workflow_state("wf-t2"))["aircraft_id"] == "SG202"

    # Duplicate safety event must NOT create a second approval workflow
    dup = asyncio.run(
        svc.process_event(_event(source_event_id="sev-t1", aircraft_id="SG101"), thread_id="wf-t1-dup")
    )
    assert dup["triage_decision"] == "END_DUPLICATE"
    assert dup["workflow_id"] == "wf-t1"

    # Stale simulation_run_id rejected without interrupting
    stale = asyncio.run(
        svc.process_event(
            _event(source_event_id="sev-stale-h", simulation_run_id="run-OLD", expected_run_id="run-NEW"),
            thread_id="wf-stale-h",
        )
    )
    assert stale["workflow_status"] == "STALE"
    assert stale["is_interrupted"] is False

    # Investigation failure degrades safely without crashing or mutating aircraft
    broken_wx = MagicMock()
    broken_wx.get_airport_weather = AsyncMock(side_effect=RuntimeError("provider down"))
    err_svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=broken_wx)
    )
    er = asyncio.run(err_svc.process_event(_event(source_event_id="sev-wx-err"), thread_id="wf-wx-err"))
    assert er["execution_status"] == "NOT_EXECUTED"
    assert any("WEATHER_FETCH_FAILED" in e["error"] for e in er["errors"])


def test_agentic_api_endpoints_status_404_and_409() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None)
    )
    asyncio.run(svc.process_event(_event(source_event_id="sev-api-q"), thread_id="wf-api-q"))
    asyncio.run(
        svc.process_event(
            _event(source_event_id="sev-api-nom", event_category="ROUTE_MISSING", event_severity="INFO"),
            thread_id="wf-api-nom",
        )
    )

    prev = getattr(app.state, "agentic_service", None)
    app.state.agentic_service = svc
    client = TestClient(app)
    try:
        st = client.get("/api/agentic/status")
        assert st.status_code == 200
        assert st.json()["approval_resume_implemented"] is True
        assert st.json()["autonomous_execution"] is False

        wf_list = client.get("/api/agentic/workflows")
        assert wf_list.status_code == 200
        assert wf_list.json()["total"] == 2

        pending = client.get("/api/agentic/workflows/wf-api-q/approval")
        assert pending.status_code == 200
        assert pending.json()["workflow_status"] == "PENDING_APPROVAL"
        assert pending.json()["approval_payload"]["source_event_id"] == "sev-api-q"

        not_pending = client.get("/api/agentic/workflows/wf-api-nom/approval")
        assert not_pending.status_code == 409

        missing_wf = client.get("/api/agentic/workflows/wf-does-not-exist")
        assert missing_wf.status_code == 404

        missing_ap = client.get("/api/agentic/workflows/wf-does-not-exist/approval")
        assert missing_ap.status_code == 404
    finally:
        app.state.agentic_service = prev
