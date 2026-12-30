"""Unit tests for Phase 3 Aviation Safety Intelligence Engine & APIs."""

from fastapi.testclient import TestClient

from app.main import app
from app.models.safety import RiskLevel, SafetyEventStatus
from app.safety.engine import SafetyEngine

client = TestClient(app)


def test_safety_rules_and_missing_data_not_treated_as_safe() -> None:
    eng = SafetyEngine()
    assessment = eng.evaluate_aircraft(
        aircraft_id="REAL-MISSING",
        source="REAL",
        latitude=None,
        longitude=None,
        altitude_ft=None,
        groundspeed_kts=None,
        flight_phase="UNKNOWN",
        origin_icao=None,
        destination_icao=None,
        fuel_capacity_kg=None,
        fuel_remaining_kg=None,
        fuel_flow_kg_per_hour=None,
        observation_age_seconds=250.0,
    )
    assert assessment.risk_score >= 50
    assert assessment.overall_risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
    assert "fuel_remaining_kg" in assessment.missing_information
    assert any(r.rule_id == "DATA_STALE" for r in assessment.triggered_rules)
    assert any(r.rule_id == "POSITION_MISSING" for r in assessment.triggered_rules)


def test_conflict_detection_and_event_deduplication() -> None:
    eng = SafetyEngine()
    a1 = eng.evaluate_aircraft(
        aircraft_id="SIM-A",
        source="SIMULATED",
        latitude=17.24,
        longitude=78.43,
        altitude_ft=35000,
        groundspeed_kts=450,
        flight_phase="CRUISE",
        origin_icao="VOHS",
        destination_icao="VIDP",
        fuel_capacity_kg=19000,
        fuel_remaining_kg=1500,  # critical/low
        fuel_flow_kg_per_hour=2400,
        other_aircraft=[
            {"aircraft_id": "SIM-B", "latitude": 17.25, "longitude": 78.44, "altitude_ft": 35200}
        ],
    )
    rule_ids = {r.rule_id for r in a1.triggered_rules}
    assert "CONFLICT_ADVISORY" in rule_ids
    assert "FUEL_CRITICAL" in rule_ids or "FUEL_LOW" in rule_ids

    first_count = len(eng.list_events(aircraft_id="SIM-A"))
    # Re-evaluating unchanged condition must NOT create duplicate events
    eng.evaluate_aircraft(
        aircraft_id="SIM-A",
        source="SIMULATED",
        latitude=17.24,
        longitude=78.43,
        altitude_ft=35000,
        groundspeed_kts=450,
        flight_phase="CRUISE",
        origin_icao="VOHS",
        destination_icao="VIDP",
        fuel_capacity_kg=19000,
        fuel_remaining_kg=1500,
        fuel_flow_kg_per_hour=2400,
        other_aircraft=[
            {"aircraft_id": "SIM-B", "latitude": 17.25, "longitude": 78.44, "altitude_ft": 35200}
        ],
    )
    assert len(eng.list_events(aircraft_id="SIM-A")) == first_count


def test_safety_api_endpoints_and_event_status_update() -> None:
    rules_res = client.get("/api/safety/rules")
    assert rules_res.status_code == 200
    assert rules_res.json()["total"] >= 8

    assess_res = client.post(
        "/api/safety/assess",
        json={"aircraft_id": "SG302", "route_distance_nm": 1600.0, "reserve_minutes": 45},
    )
    assert assess_res.status_code == 200
    body = assess_res.json()
    assert body["aircraft_id"] == "SG302"
    assert any(r["rule_id"] == "FUEL_INSUFFICIENT_ROUTE" for r in body["triggered_rules"])

    evs = client.get("/api/safety/events?aircraft_id=SG302")
    assert evs.status_code == 200
    items = evs.json()["items"]
    assert len(items) >= 1

    ev_id = items[0]["event_id"]
    upd = client.patch(
        f"/api/safety/events/{ev_id}/status",
        json={"status": SafetyEventStatus.ACKNOWLEDGED.value},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "ACKNOWLEDGED"
