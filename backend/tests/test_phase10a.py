"""Phase 10A regression tests: reset integrity, run_id, takeoff blocking & stale guards."""

import pytest

from app.aviation.navigation_engine import NavigationEngine
from app.database.airport_db_repository import AirportDBRepository
from app.diversion.models import (
    DiversionAnalysis,
    DiversionDecisionRequest,
    TriggerPolicy,
    AircraftStateSnapshot,
)
from app.diversion.orchestrator import DiversionService
from app.diversion.repository import DiversionRepository
from app.models.simulation import SimFlightPhase
from app.simulation.engine import SimulationManager


def test_ai404_reset_restores_original_bengaluru_to_delhi_route():
    mgr = SimulationManager(nav_engine=NavigationEngine())
    mgr.seed_default()
    inst = mgr.get("sim-ai404-emergency")
    assert inst is not None

    run_1 = inst.run_id
    ac = inst.aircraft["AI404"]
    assert ac.origin_icao == "VOBL"
    assert ac.destination_icao == "VIDP"
    orig_dist = ac.total_distance_nm

    # Simulate diversion to VOBG
    mgr.divert_aircraft("sim-ai404-emergency", "AI404", "VOBG", reason="Test diversion")
    assert inst.aircraft["AI404"].destination_icao == "VOBG"
    assert inst.aircraft["AI404"].total_distance_nm < 100.0

    # Stop & reset -> must restore original VOBL -> VIDP and issue a new run_id
    inst.stop()
    inst.reset()
    assert inst.run_id != run_1
    ac_reset = inst.aircraft["AI404"]
    assert ac_reset.origin_icao == "VOBL"
    assert ac_reset.destination_icao == "VIDP"
    assert ac_reset.total_distance_nm == orig_dist
    assert ac_reset.flight_phase == SimFlightPhase.PARKED

    # Repeat reset cycle -> zero leakage
    inst.start()
    mgr.divert_aircraft("sim-ai404-emergency", "AI404", "VOPN", reason="Second diversion")
    assert inst.aircraft["AI404"].destination_icao == "VOPN"
    inst.reset()
    assert inst.aircraft["AI404"].destination_icao == "VIDP"
    assert inst.aircraft["AI404"].total_distance_nm == orig_dist


def test_takeoff_prohibiting_failure_blocks_takeoff():
    mgr = SimulationManager(nav_engine=NavigationEngine())
    mgr.seed_default()
    inst = mgr.get("sim-sg302")
    assert inst is not None

    inst.inject_failure(
        "SG302",
        "ENGINE_FAULT",
        severity="CRITICAL",
        policy="TAKEOFF_PROHIBITING",
        description="Engine fault detected before takeoff.",
    )
    assert inst.aircraft["SG302"].grounded_by_failure is True

    inst.start()
    inst.step(600.0)
    ac = inst.aircraft["SG302"]
    assert ac.flight_phase == SimFlightPhase.PARKED
    assert ac.groundspeed_kts == 0.0
    assert ac.distance_traveled_nm == 0.0

    # Clearing failure restores ability to depart
    inst.clear_failures("SG302")
    assert inst.aircraft["SG302"].grounded_by_failure is False
    inst.step(120.0)
    assert inst.aircraft["SG302"].distance_traveled_nm > 0.0


def test_diversion_default_five_candidates_and_stale_run_rejection(tmp_path):
    assert TriggerPolicy().max_candidates == 5

    repo = DiversionRepository(db_path=tmp_path / "div10a.db")
    svc = DiversionService(repository=repo, airport_repo=AirportDBRepository())
    from datetime import datetime, timezone

    analysis = DiversionAnalysis(
        analysis_id="diva-stale-test",
        source_safety_event_id="sev-stale-1",
        aircraft_id="AI404",
        simulation_id="sim-ai404-emergency",
        simulation_run_id="run-NEW",
        trigger_category="FUEL_LOW",
        trigger_severity="HIGH",
        trigger_description="Low fuel",
        trigger_timestamp=datetime.now(tz=timezone.utc),
        aircraft_snapshot=AircraftStateSnapshot(aircraft_id="AI404"),
    )
    repo.save(analysis)

    # Stale run_id MUST be rejected
    with pytest.raises(ValueError, match="Stale decision rejected"):
        svc.apply_decision(
            "diva-stale-test",
            DiversionDecisionRequest(
                decision="APPROVED",
                actor_id="disp-1",
                simulation_run_id="run-OLD",
            ),
        )
