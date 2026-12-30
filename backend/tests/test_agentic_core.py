"""Phase 10G.2 tests for the isolated LangGraph supervisor core."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.agentic.checkpointer import InMemoryCheckpointerProvider
from app.agentic.nodes import SupervisorNodes
from app.agentic.service import AgenticSupervisorService
from app.database.airport_db_repository import AirportDBRepository


def _base_event(**overrides) -> dict:
    base = {
        "source_event_id": "sev-test-001",
        "simulation_run_id": "run-100",
        "expected_run_id": "run-100",
        "aircraft_id": "SG302",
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


def test_nominal_and_non_qualifying_events_route_to_end() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None)
    )
    nominal = asyncio.run(
        svc.process_event(
            _base_event(
                source_event_id="sev-nom-1",
                event_category="ROUTE_MISSING",
                event_severity="INFO",
            )
        )
    )
    assert nominal["triage_decision"] == "END_NOMINAL"
    assert nominal["execution_status"] == "NOT_EXECUTED"
    assert "weather_evidence" not in nominal
    assert "ranked_alternates" not in nominal

    low = asyncio.run(
        svc.process_event(
            _base_event(
                source_event_id="sev-low-1",
                event_category="FUEL_CRITICAL",
                event_severity="LOW",
            )
        )
    )
    assert low["triage_decision"] == "END_NOMINAL"
    assert low["approval_status"] == "NOT_REQUIRED"


def test_qualifying_event_runs_parallel_branches_and_merges_safely() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None)
    )
    res = asyncio.run(svc.process_event(_base_event(source_event_id="sev-qual-1")))

    assert res["triage_decision"] == "INVESTIGATE"
    assert "weather_evidence" in res
    assert "ranked_alternates" in res
    assert "investigation_outcome" in res
    assert res["execution_status"] == "NOT_EXECUTED"
    assert res["selected_alternate"] is None

    # Parallel timestamps must BOTH be preserved (dict reducer)
    ts = res["timestamps"]
    assert "monitor_at" in ts
    assert "triage_at" in ts
    assert "weather_at" in ts
    assert "alternate_at" in ts
    assert "merged_at" in ts

    # Missing weather & NOTAM MUST remain UNKNOWN
    assert res["weather_evidence"]["origin"]["status"] == "UNKNOWN"
    assert res["weather_evidence"]["destination"]["status"] == "UNKNOWN"
    assert res["weather_evidence"]["notam"]["status"] == "UNKNOWN"
    assert res["investigation_outcome"]["notam_status"] == "UNKNOWN"
    assert res["investigation_outcome"]["autonomous_execution"] is False

    # Parallel provenance entries from both branches preserved
    sources = {p["source"] for p in res["provenance"]}
    assert "SafetyEngine" in sources
    assert "NOTAM" in sources
    assert "diversion_engine" in sources


def test_insufficient_runway_evidence_is_not_treated_as_suitable() -> None:
    # Empty repo -> no runway/airport evidence -> INSUFFICIENT_DATA, never fabricated
    empty_repo = MagicMock(spec=AirportDBRepository)
    empty_repo.is_available = False
    empty_repo.find_nearby.return_value = MagicMock(items=[])
    empty_repo.get_airport_detail.return_value = None

    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=empty_repo, weather_service=None)
    )
    res = asyncio.run(svc.process_event(_base_event(source_event_id="sev-empty-1")))
    assert res["investigation_outcome"]["status"] == "INSUFFICIENT_DATA"
    assert res["investigation_outcome"]["recommended_alternate"] is None
    assert res["selected_alternate"] is None


def test_stale_run_rejected_and_duplicate_event_ignored() -> None:
    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None)
    )

    stale = asyncio.run(
        svc.process_event(
            _base_event(
                source_event_id="sev-stale-1",
                simulation_run_id="run-OLD",
                expected_run_id="run-NEW",
            )
        )
    )
    assert stale["triage_decision"] == "END_REJECTED_STALE"
    assert any(e["error"] == "STALE_SIMULATION_RUN_ID" for e in stale["errors"])
    assert "weather_evidence" not in stale

    first = asyncio.run(
        svc.process_event(_base_event(source_event_id="sev-dup-1"), thread_id="wf-dup-first")
    )
    assert first["triage_decision"] == "INVESTIGATE"
    assert first["workflow_id"] == "wf-dup-first"

    second = asyncio.run(
        svc.process_event(_base_event(source_event_id="sev-dup-1"), thread_id="wf-dup-second")
    )
    assert second["triage_decision"] == "END_DUPLICATE"
    assert second["workflow_id"] == "wf-dup-first"


def test_thread_isolation_and_exception_capture() -> None:
    cp = InMemoryCheckpointerProvider()
    assert cp.is_durable is False

    svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=None),
        checkpointer_provider=cp,
    )
    r1 = asyncio.run(
        svc.process_event(
            _base_event(source_event_id="sev-iso-1", aircraft_id="SG101"),
            thread_id="wf-iso-1",
        )
    )
    r2 = asyncio.run(
        svc.process_event(
            _base_event(source_event_id="sev-iso-2", aircraft_id="SG202"),
            thread_id="wf-iso-2",
        )
    )
    assert r1["workflow_id"] == "wf-iso-1"
    assert r2["workflow_id"] == "wf-iso-2"
    assert svc.get_workflow_result("wf-iso-1")["aircraft_id"] == "SG101"
    assert svc.get_workflow_result("wf-iso-2")["aircraft_id"] == "SG202"

    # Simulate unexpected weather service failure -> captured cleanly, no crash
    broken_wx = MagicMock()
    broken_wx.get_airport_weather = AsyncMock(side_effect=RuntimeError("boom"))
    err_svc = AgenticSupervisorService(
        nodes=SupervisorNodes(airport_repo=AirportDBRepository(), weather_service=broken_wx)
    )
    er = asyncio.run(err_svc.process_event(_base_event(source_event_id="sev-err-1")))
    assert er["execution_status"] == "NOT_EXECUTED"
    assert any("WEATHER_FETCH_FAILED" in e["error"] for e in er["errors"])
    assert er["weather_evidence"]["origin"]["status"] == "UNKNOWN"
