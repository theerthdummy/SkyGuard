"""Comprehensive Phase 10J platform tests: 77-scenario catalogue, honesty statuses & WAL persistence."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.conditions.recovery.comprehensive_catalog import (
    ALL_SCENARIOS,
    ScenarioImplementationStatus,
    get_catalogue_statistics,
    get_comprehensive_scenario,
    list_comprehensive_scenarios,
)
from app.conditions.recovery.recovery_repository import RecoveryRepository
from app.main import app

client = TestClient(app)


def test_seventy_seven_unique_scenarios_and_honest_statuses() -> None:
    assert len(ALL_SCENARIOS) == 77
    ids = [s.scenario_id for s in ALL_SCENARIOS]
    assert len(ids) == len(set(ids)), "Duplicate scenario_id found!"

    stats = get_catalogue_statistics()
    assert stats["total"] == 77
    st = stats["by_implementation_status"]
    assert st.get("IMPLEMENTED", 0) > 0
    assert st.get("PARTIAL", 0) > 0
    assert st.get("CATALOGUE_ONLY", 0) > 0
    assert sum(st.values()) == 77

    # All 8 categories populated
    assert len(stats["by_category"]) == 8

    # Transponder (NAV-15) and TCAS (NAV-16) strictly distinct
    nav15 = get_comprehensive_scenario("NAV-15")
    nav16 = get_comprehensive_scenario("NAV-16")
    assert nav15 is not None and nav16 is not None
    assert nav15.state_flags["transponder_status"] == "FAILED"
    assert nav15.state_flags["tcas_status"] == "OPERATIONAL"
    assert nav16.state_flags["tcas_status"] == "FAILED"
    assert nav16.state_flags["transponder_status"] == "OPERATIONAL"

    # Bird strike without confirmed damage preserves UNKNOWN
    ext01 = get_comprehensive_scenario("EXT-01")
    assert ext01 is not None
    assert ext01.state_flags["damage_status"] == "UNKNOWN"


def test_catalogue_only_injection_rejected_and_implemented_persisted() -> None:
    cat_only = list_comprehensive_scenarios(implementation_status="CATALOGUE_ONLY")[0]
    rej = client.post("/api/recovery/scenarios/inject", json={"scenario_id": cat_only.scenario_id})
    assert rej.status_code == 422
    assert "CATALOGUE_ONLY" in rej.json()["detail"]

    missing = client.post("/api/recovery/scenarios/inject", json={"scenario_id": "NO-SUCH-99"})
    assert missing.status_code == 404

    ok = client.post(
        "/api/recovery/scenarios/inject",
        json={"scenario_id": "EXT-01"},
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["scenario_id"] == "EXT-01"
    assert body["damage_status"] == "UNKNOWN"
    assert body["triggers_auto_diversion"] is False


def test_recovery_repository_wal_persistence_across_restart(tmp_path: Path) -> None:
    db = tmp_path / "test_recovery.db"
    r1 = RecoveryRepository(db_path=db)
    r1.save_incident(
        {
            "incident_id": "inc-wal-1",
            "scenario_id": "NAV-15",
            "simulation_id": "sim-sg302",
            "simulation_run_id": "run-1",
            "aircraft_id": "SG302",
            "category": "NAVIGATION_AVIONICS",
            "classification": "RECOVERABLE",
            "implementation_status": "IMPLEMENTED",
            "severity": "MODERATE",
            "status": "ACTIVE",
            "state_flags": {"transponder_status": "FAILED"},
            "damage_status": None,
        }
    )
    r1.append_audit("inc-wal-1", "SYSTEM", "SCENARIO_INJECTED", "ACTIVE", "test")

    # Simulate process restart with new repository instance
    r2 = RecoveryRepository(db_path=db)
    items = r2.list_incidents()
    assert len(items) == 1
    assert items[0]["scenario_id"] == "NAV-15"
    assert items[0]["state_flags"]["transponder_status"] == "FAILED"
    assert r2.stats()["total_incidents"] == 1


def test_comprehensive_catalogue_api_filters_and_stats() -> None:
    r = client.get("/api/recovery/catalogue/comprehensive", params={"category": "WEATHER_ENVIRONMENT"})
    assert r.status_code == 200
    assert r.json()["total"] == 12

    r_imp = client.get("/api/recovery/catalogue/comprehensive", params={"implementation_status": "IMPLEMENTED"})
    assert r_imp.status_code == 200
    assert r_imp.json()["total"] > 0
    assert all(i["implementation_status"] == "IMPLEMENTED" for i in r_imp.json()["items"])

    st = client.get("/api/recovery/catalogue/stats")
    assert st.status_code == 200
    assert st.json()["total"] == 77

    plat = client.get("/api/recovery/stats")
    assert plat.status_code == 200
    assert plat.json()["catalogue"]["total"] == 77
