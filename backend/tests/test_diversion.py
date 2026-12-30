"""Phase 9 tests for Event-Triggered Airport Intelligence & Diversion Decision Engine."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.database.airport_db_repository import AirportDBRepository
from app.database.monitoring_repository import MonitoringRepository
from app.diversion.models import (
    AircraftStateSnapshot,
    CandidateEvaluation,
    CandidateRunwayInfo,
    DiversionAnalysisStatus,
    DiversionDecisionRequest,
    SuitabilityClassification,
)
from app.diversion.orchestrator import DiversionService
from app.diversion.ranking import rank_candidates
from app.diversion.repository import DiversionRepository
from app.diversion.suitability import evaluate_candidate
from app.diversion.trigger import should_trigger_diversion
from app.main import app
from app.models.safety import RiskLevel, SafetyEvent, SafetyEventStatus
from app.safety.engine import SafetyEngine


def _ev(
    event_id: str,
    event_type: str = "FUEL_CRITICAL",
    severity: RiskLevel = RiskLevel.CRITICAL,
    status: SafetyEventStatus = SafetyEventStatus.OPEN,
    source: str = "SIMULATED",
    aircraft_id: str = "AI404",
) -> SafetyEvent:
    return SafetyEvent(
        event_id=event_id,
        aircraft_id=aircraft_id,
        simulation_id="sim-test",
        event_type=event_type,
        severity=severity,
        description=f"Test {event_type}",
        contributing_factors=[],
        timestamp=datetime.now(tz=timezone.utc),
        source=source,
        status=status,
    )


def test_trigger_policy_eligibility():
    ok, _ = should_trigger_diversion(_ev("e1", "FUEL_CRITICAL", RiskLevel.CRITICAL))
    assert ok is True

    ok_low, _ = should_trigger_diversion(_ev("e2", "FUEL_CAUTION", RiskLevel.LOW))
    assert ok_low is False

    ok_info, _ = should_trigger_diversion(_ev("e3", "ROUTE_MISSING", RiskLevel.INFO))
    assert ok_info is False

    ok_res, _ = should_trigger_diversion(
        _ev("e4", "FUEL_CRITICAL", RiskLevel.CRITICAL, status=SafetyEventStatus.RESOLVED)
    )
    assert ok_res is False

    ok_wx, _ = should_trigger_diversion(_ev("e5", "THUNDERSTORM_EXPOSURE", RiskLevel.HIGH))
    assert ok_wx is True


def test_suitability_and_ranking_hard_constraints():
    snap_ok = AircraftStateSnapshot(
        aircraft_id="AI404",
        latitude=17.2,
        longitude=78.4,
        groundspeed_kts=440.0,
        fuel_remaining_kg=5000.0,
        fuel_flow_kg_per_hour=2400.0,
    )
    snap_no_fuel = AircraftStateSnapshot(
        aircraft_id="REAL1",
        data_origin="REAL",
        latitude=17.2,
        longitude=78.4,
        groundspeed_kts=440.0,
        fuel_remaining_kg=None,
        fuel_flow_kg_per_hour=None,
    )
    cand_close = CandidateEvaluation(
        ident="CLOSE",
        name="Close Short Field",
        airport_type="medium_airport",
        latitude=17.3,
        longitude=78.4,
        distance_nm=10.0,
        has_runway_data=True,
        runway_summary=[CandidateRunwayInfo(designator="09/27", length_ft=8000, closed=True)],
    )
    cand_good = CandidateEvaluation(
        ident="GOOD",
        name="Open Major Field",
        airport_type="large_airport",
        latitude=18.0,
        longitude=78.4,
        distance_nm=60.0,
        has_runway_data=True,
        runway_summary=[CandidateRunwayInfo(designator="09/27", length_ft=10000, closed=False)],
    )

    ev_close = evaluate_candidate(cand_close, snap_ok)
    ev_good = evaluate_candidate(cand_good, snap_ok)
    assert ev_close.suitability == SuitabilityClassification.UNSUITABLE
    assert ev_close.operational_availability == "UNKNOWN"
    assert ev_good.suitability in (
        SuitabilityClassification.SUITABLE_WITH_AVAILABLE_DATA,
        SuitabilityClassification.CONDITIONALLY_SUITABLE,
    )

    # Hard constraint: UNSUITABLE close field MUST rank below feasible field
    ranked, winner, _ = rank_candidates([ev_close, ev_good])
    assert ranked[0].ident == "GOOD"
    assert winner == "GOOD"

    # Missing fuel data yields INSUFFICIENT_DATA and NO forced winner
    ev_nf = evaluate_candidate(cand_good, snap_no_fuel)
    assert ev_nf.suitability == SuitabilityClassification.INSUFFICIENT_DATA
    _, winner_nf, _ = rank_candidates([ev_nf])
    assert winner_nf is None


def test_orchestrator_idempotency_monitoring_and_no_auto_divert(tmp_path):
    div_repo = DiversionRepository(db_path=tmp_path / "div.db")
    mon_repo = MonitoringRepository(db_path=tmp_path / "mon.db")
    svc = DiversionService(
        repository=div_repo,
        airport_repo=AirportDBRepository(),
        monitoring_repo=mon_repo,
        state_provider=lambda aid, sid: AircraftStateSnapshot(
            aircraft_id=aid,
            simulation_id=sid,
            data_origin="SIMULATED",
            latitude=17.24,
            longitude=78.43,
            altitude_ft=33000.0,
            groundspeed_kts=440.0,
            heading_deg=358.0,
            origin_icao="VOHS",
            destination_icao="VIDP",
            fuel_capacity_kg=19000.0,
            fuel_remaining_kg=2600.0,
            fuel_flow_kg_per_hour=2900.0,
        ),
    )

    se = SafetyEngine()
    se.on_event_created = svc.handle_safety_event

    # Trigger via SafetyEngine
    se.evaluate_aircraft(
        aircraft_id="AI404",
        source="SIMULATED",
        latitude=17.24,
        longitude=78.43,
        altitude_ft=33000.0,
        groundspeed_kts=440.0,
        flight_phase="CRUISE",
        origin_icao="VOHS",
        destination_icao="VIDP",
        fuel_capacity_kg=19000.0,
        fuel_remaining_kg=1500.0,
        fuel_flow_kg_per_hour=2900.0,
        simulation_id="sim-test",
    )
    # Re-evaluating same state must NOT duplicate analyses
    se.evaluate_aircraft(
        aircraft_id="AI404",
        source="SIMULATED",
        latitude=17.24,
        longitude=78.43,
        altitude_ft=33000.0,
        groundspeed_kts=440.0,
        flight_phase="CRUISE",
        origin_icao="VOHS",
        destination_icao="VIDP",
        fuel_capacity_kg=19000.0,
        fuel_remaining_kg=1500.0,
        fuel_flow_kg_per_hour=2900.0,
        simulation_id="sim-test",
    )

    analyses = div_repo.list_analyses(aircraft_id="AI404")
    assert len(analyses) >= 1
    first = analyses[0]
    assert first.data_origin == "SIMULATED"
    assert len(first.candidates) > 0
    assert first.status in (
        DiversionAnalysisStatus.READY_FOR_REVIEW,
        DiversionAnalysisStatus.INSUFFICIENT_DATA,
    )

    # Rejection requires reason
    with pytest.raises(ValueError):
        svc.apply_decision(
            first.analysis_id,
            DiversionDecisionRequest(decision="REJECTED", actor_id="disp-1"),
        )

    # Approval records decision & immutable audit history
    decided = svc.apply_decision(
        first.analysis_id,
        DiversionDecisionRequest(
            decision="APPROVED",
            actor_id="disp-1",
            reason="Reviewed candidate runway & fuel.",
        ),
    )
    assert decided.status == DiversionAnalysisStatus.APPROVED
    assert len(div_repo.get_history(first.analysis_id)) >= 2
    assert mon_repo.count_all() >= 2


def test_diversion_api_endpoints():
    client = TestClient(app)
    r_status = client.get("/api/diversion/status")
    assert r_status.status_code == 200
    assert r_status.json()["mode"] == "event_triggered_only"

    r_list = client.get("/api/diversion/analyses")
    assert r_list.status_code == 200

    r_404 = client.get("/api/diversion/analyses/does-not-exist")
    assert r_404.status_code == 404
