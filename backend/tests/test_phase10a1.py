"""Phase 10A.1 acceptance & regression tests."""

from fastapi.testclient import TestClient

from app.api.routes.diversion import diversion_repo
from app.api.routes.simulations import manager as sim_manager
from app.main import app


def test_failure_catalog_validation_duplicate_and_clear():
    client = TestClient(app)

    r_cat = client.get("/api/simulations/failures/catalog")
    assert r_cat.status_code == 200
    ids = {item["failure_id"] for item in r_cat.json()["items"]}
    assert "ENGINE_FAULT_GROUND" in ids
    assert "FUEL_LEAK_AIRBORNE" in ids

    # Reset cleanly first
    client.post("/api/simulations/sim-sg302/reset")

    # Invalid failure ID rejected with 422
    r_bad = client.post(
        "/api/simulations/sim-sg302/aircraft/SG302/failure",
        json={"failure_id": "MADE_UP_FAILURE"},
    )
    assert r_bad.status_code == 422

    # Valid ground failure injects, sets SIMULATED & grounds aircraft
    r_ok = client.post(
        "/api/simulations/sim-sg302/aircraft/SG302/failure",
        json={"failure_id": "ENGINE_FAULT_GROUND"},
    )
    assert r_ok.status_code == 200
    ac = r_ok.json()["aircraft"][0]
    assert ac["grounded_by_failure"] is True
    assert ac["source"] == "SIMULATED"

    # Duplicate injection rejected with 409
    r_dup = client.post(
        "/api/simulations/sim-sg302/aircraft/SG302/failure",
        json={"failure_id": "ENGINE_FAULT_GROUND"},
    )
    assert r_dup.status_code == 409

    # Clear removes failure & ungrounds
    r_clr = client.delete("/api/simulations/sim-sg302/aircraft/SG302/failure")
    assert r_clr.status_code == 200
    assert r_clr.json()["aircraft"][0]["grounded_by_failure"] is False
    assert r_clr.json()["aircraft"][0]["active_failures"] == []


def test_airborne_failure_return_to_origin_approval_and_repeated_reset():
    client = TestClient(app)
    client.post("/api/simulations/sim-ai404-emergency/reset")
    inst = sim_manager.get("sim-ai404-emergency")
    assert inst is not None
    run_1 = inst.run_id

    # Advance AI404 into airborne phase (from VOBL toward VIDP)
    inst.start()
    inst.step(600.0)
    ac_air = inst.aircraft["AI404"]
    assert ac_air.altitude_ft > 0
    assert ac_air.origin_icao == "VOBL"
    assert ac_air.destination_icao == "VIDP"

    # Inject airborne failure -> preserves airborne state & triggers diversion analysis
    r_fail = client.post(
        "/api/simulations/sim-ai404-emergency/aircraft/AI404/failure",
        json={"failure_id": "FUEL_LEAK_AIRBORNE"},
    )
    assert r_fail.status_code == 200
    ac_after = r_fail.json()["aircraft"][0]
    assert ac_after["altitude_ft"] > 0  # did NOT drop to PARKED
    assert ac_after["grounded_by_failure"] is False
    assert ac_after["destination_icao"] == "VIDP"  # no auto-divert!

    # Check diversion analyses include departure airport VOBL as a candidate
    analyses = client.get("/api/diversion/aircraft/AI404").json()
    assert len(analyses) >= 1
    matching = [a for a in analyses if a.get("simulation_run_id") == run_1]
    assert len(matching) >= 1
    analysis = matching[0]
    idents = {c["ident"] for c in analysis["candidates"]}
    assert "VOBL" in idents

    # Cannot execute before APPROVED
    r_pre = client.post(f"/api/diversion/analyses/{analysis['analysis_id']}/execute")
    assert r_pre.status_code == 409

    # Approve return to origin VOBL
    r_app = client.patch(
        f"/api/diversion/analyses/{analysis['analysis_id']}/decision",
        json={
            "decision": "APPROVED",
            "actor_id": "disp-test",
            "reason": "Return to origin approved",
            "selected_candidate_ident": "VOBL",
            "simulation_run_id": run_1,
        },
    )
    assert r_app.status_code == 200

    # Execute approved diversion -> runtime route becomes VOBL
    r_exec = client.post(f"/api/diversion/analyses/{analysis['analysis_id']}/execute")
    assert r_exec.status_code == 200
    assert r_exec.json()["new_destination"] == "VOBL"

    # Reset cycle 1 -> restores VOBL -> VIDP, new run_id, clears failures
    client.post("/api/simulations/sim-ai404-emergency/stop")
    r_rst1 = client.post("/api/simulations/sim-ai404-emergency/reset").json()
    assert r_rst1["run_id"] != run_1
    assert r_rst1["aircraft"][0]["destination_icao"] == "VIDP"
    assert r_rst1["aircraft"][0]["active_failures"] == []

    # Old approved analysis cannot execute against new run_id
    r_stale = client.post(f"/api/diversion/analyses/{analysis['analysis_id']}/execute")
    assert r_stale.status_code == 409

    # Reset cycle 2 -> remains clean
    r_rst2 = client.post("/api/simulations/sim-ai404-emergency/reset").json()
    assert r_rst2["aircraft"][0]["origin_icao"] == "VOBL"
    assert r_rst2["aircraft"][0]["destination_icao"] == "VIDP"
