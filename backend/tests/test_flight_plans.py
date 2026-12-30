"""Phase 10C tests for Flight Planner, validation, persistence & simulation launch."""

from fastapi.testclient import TestClient

from app.flight_planner.models import (
    CreateFlightPlanRequest,
    PlannedWaypoint,
    PlanValidationStatus,
)
from app.flight_planner.validator import build_route_geometry
from app.main import app


def test_antimeridian_route_geometry_splits_cleanly():
    dist, geom = build_route_geometry(10.0, 178.0, 10.0, -178.0, [])
    assert dist > 0
    assert geom["type"] in ("LineString", "MultiLineString")


def test_flight_plan_full_lifecycle_and_snapshot_isolation():
    client = TestClient(app)

    # Create a test fleet aircraft with explicit specs
    ac_res = client.post(
        "/api/fleet/aircraft",
        json={
            "registration": "VT-FP-TEST",
            "callsign": "FPT101",
            "manufacturer": "Airbus",
            "model": "A320",
            "category": "Narrowbody",
            "catalogue_id": "airbus-a320",
            "characteristics": {
                "max_fuel_capacity_kg": 19000,
                "cruise_speed_kts": 450,
                "service_ceiling_ft": 39000,
            },
            "performance": {
                "fuel_flow_cruise_kg_per_hour": 2400,
            },
        },
    )
    if ac_res.status_code == 409:
        # clean prior run if interrupted
        items = client.get("/api/fleet/aircraft", params={"q": "VT-FP-TEST"}).json()
        for i in items:
            client.delete(f"/api/fleet/aircraft/{i['aircraft_id']}")
        ac_res = client.post(
            "/api/fleet/aircraft",
            json={
                "registration": "VT-FP-TEST",
                "callsign": "FPT101",
                "manufacturer": "Airbus",
                "model": "A320",
                "category": "Narrowbody",
                "catalogue_id": "airbus-a320",
                "characteristics": {
                    "max_fuel_capacity_kg": 19000,
                    "cruise_speed_kts": 450,
                    "service_ceiling_ft": 39000,
                },
                "performance": {
                    "fuel_flow_cruise_kg_per_hour": 2400,
                },
            },
        )
    assert ac_res.status_code == 201
    ac_id = ac_res.json()["aircraft_id"]

    # Exceeding ceiling -> INVALID
    r_bad = client.post(
        "/api/flight-plans/validate",
        json={
            "name": "Too High",
            "aircraft_id": ac_id,
            "departure_icao": "VOHS",
            "destination_icao": "VIDP",
            "cruise_altitude_ft": 45000,
        },
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["status"] == PlanValidationStatus.INVALID.value

    # Create valid multi-waypoint flight plan
    r_fp = client.post(
        "/api/flight-plans",
        json={
            "name": "HYD-DEL Test Plan",
            "aircraft_id": ac_id,
            "departure_icao": "VOHS",
            "destination_icao": "VIDP",
            "waypoints": [{"identifier": "MID1", "latitude": 23.0, "longitude": 77.8}],
            "cruise_altitude_ft": 35000,
            "cruise_speed_kts": 450,
            "initial_fuel_kg": 9000,
        },
    )
    assert r_fp.status_code == 201
    plan = r_fp.json()
    plan_id = plan["plan_id"]
    assert plan["validation_status"] == PlanValidationStatus.VALID.value
    assert plan["aircraft_snapshot"]["registration"] == "VT-FP-TEST"
    assert plan["total_distance_nm"] > 600

    # Edit saved aircraft -> flight plan snapshot MUST remain unchanged
    client.patch(f"/api/fleet/aircraft/{ac_id}", json={"callsign": "NEW999"})
    fetched = client.get(f"/api/flight-plans/{plan_id}").json()
    assert fetched["aircraft_snapshot"]["callsign"] == "FPT101"

    # Duplicate plan
    r_dup = client.post(f"/api/flight-plans/{plan_id}/duplicate")
    assert r_dup.status_code == 201
    dup_id = r_dup.json()["plan_id"]

    # Launch simulation from plan -> generates isolated run_id
    r_launch = client.post(f"/api/flight-plans/{plan_id}/launch-simulation")
    assert r_launch.status_code == 200
    assert r_launch.json()["departure_icao"] == "VOHS"
    assert r_launch.json()["destination_icao"] == "VIDP"
    assert r_launch.json()["run_id"].startswith("run-")

    # Cleanup
    client.delete(f"/api/flight-plans/{plan_id}")
    client.delete(f"/api/flight-plans/{dup_id}")
    client.delete(f"/api/fleet/aircraft/{ac_id}")
