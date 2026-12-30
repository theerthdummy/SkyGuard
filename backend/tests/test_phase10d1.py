"""Phase 10D.1 tests: unified interpretation, bird strike, ambiguity & confirm gate."""

from fastapi.testclient import TestClient

from app.main import app


def test_unified_interpreter_classifications_and_fallback_label():
    client = TestClient(app)

    # Bird strike -> WILDLIFE_HAZARD / BIRD_STRIKE_SIM (NOT AIRCRAFT_FAILURE!)
    r_bird = client.post("/api/conditions/interpret", json={"description": "Bird strike during climb"})
    assert r_bird.status_code == 200
    b = r_bird.json()
    assert b["classification_group"] == "WILDLIFE_HAZARD"
    assert b["canonical_event_id"] == "BIRD_STRIKE_SIM"
    assert b["implementation_status"] == "INFORMATIONAL"
    assert b["interpreter_provider"] == "deterministic_fallback"
    assert b["supported_for_injection"] is True

    # Birds near airport -> WILDLIFE_HAZARD
    r_near = client.post("/api/conditions/interpret", json={"description": "Birds near the runway"})
    assert r_near.json()["classification_group"] == "WILDLIFE_HAZARD"

    # Wildlife on runway -> WILDLIFE_ON_RUNWAY_SIM
    r_wl = client.post("/api/conditions/interpret", json={"description": "Wildlife on runway 09"})
    assert r_wl.json()["canonical_event_id"] == "WILDLIFE_ON_RUNWAY_SIM"

    # Engine stopped after bird strike -> ambiguous, requires clarification, NO auto damage
    r_comp = client.post("/api/conditions/interpret", json={"description": "Engine stopped after bird strike"})
    c = r_comp.json()
    assert c["classification_group"] == "WILDLIFE_HAZARD"
    assert c["ambiguous"] is True
    assert c["requires_clarification"] is True
    assert c["supported_for_injection"] is False

    # Left engine failure -> AIRCRAFT_FAILURE (UNAVAILABLE)
    r_eng = client.post("/api/conditions/interpret", json={"description": "Left engine failure"})
    assert r_eng.json()["classification_group"] == "AIRCRAFT_FAILURE"
    assert r_eng.json()["supported_for_injection"] is False

    # Severe turbulence -> WEATHER_HAZARD
    r_turb = client.post("/api/conditions/interpret", json={"description": "Severe turbulence ahead"})
    assert r_turb.json()["classification_group"] == "WEATHER_HAZARD"
    assert r_turb.json()["canonical_event_id"] == "SEVERE_TURBULENCE_SIM"

    # Airport obstruction -> AIRPORT_INCIDENT
    r_rwy = client.post("/api/conditions/interpret", json={"description": "Runway obstruction reported"})
    assert r_rwy.json()["classification_group"] == "AIRPORT_INCIDENT"

    # Unknown -> UNKNOWN + clarification required
    r_unk = client.post("/api/conditions/interpret", json={"description": "Something happened"})
    assert r_unk.json()["classification_group"] == "UNKNOWN"
    assert r_unk.json()["requires_clarification"] is True
    assert r_unk.json()["supported_for_injection"] is False


def test_interpret_confirm_gate_idempotency_and_provenance():
    client = TestClient(app)

    # Unknown interpretation -> 404
    r_404 = client.post("/api/conditions/interpret/confirm", json={"interpretation_id": "int-doesnotexist"})
    assert r_404.status_code == 404

    # Ambiguous compound event -> 422
    comp_id = client.post(
        "/api/conditions/interpret",
        json={"description": "Engine stopped after bird strike"},
    ).json()["interpretation_id"]
    r_amb = client.post("/api/conditions/interpret/confirm", json={"interpretation_id": comp_id})
    assert r_amb.status_code == 422

    # Valid bird strike -> interpret does NOT create event; confirm creates SIMULATED event
    before_count = len(client.get("/api/conditions/environment/events").json())
    div_before = len(client.get("/api/diversion/analyses").json())

    interp = client.post(
        "/api/conditions/interpret",
        json={"description": "Bird strike during climb"},
    ).json()
    assert len(client.get("/api/conditions/environment/events").json()) == before_count

    r_ok = client.post(
        "/api/conditions/interpret/confirm",
        json={"interpretation_id": interp["interpretation_id"], "scope": "VOHS"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["provenance"] == "SIMULATED"
    assert body["canonical_event_id"] == "BIRD_STRIKE_SIM"
    assert body["support_status"] == "INFORMATIONAL"

    # No automatic diversion created for informational bird strike
    assert len(client.get("/api/diversion/analyses").json()) == div_before

    # Repeated confirmation rejected with 409
    r_dup = client.post(
        "/api/conditions/interpret/confirm",
        json={"interpretation_id": interp["interpretation_id"], "scope": "VOHS"},
    )
    assert r_dup.status_code == 409

    # Resolve created test event cleanly
    client.post(f"/api/conditions/environment/events/{body['event_id']}/resolve")
