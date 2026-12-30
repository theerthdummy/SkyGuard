"""Unit tests for Phase 1D Fuel & Performance Engine."""

import pytest
from fastapi.testclient import TestClient

from app.aviation.fuel_engine import (
    PerformanceRegistry,
    build_fuel_state,
    classify_fuel_status,
    compute_endurance_seconds,
    compute_fuel_consumed,
    compute_fuel_percentage,
    compute_range_nm,
)
from app.main import app
from app.models.aircraft import (
    AircraftFuel,
    AircraftIdentity,
    AircraftPosition,
    AircraftSource,
    AircraftState,
)
from app.models.performance import FuelDataSource, FuelStatus

client = TestClient(app)


def test_fuel_math_and_validation() -> None:
    assert compute_fuel_percentage(8000, 19000) == 42.1
    assert compute_fuel_percentage(None, 19000) is None
    with pytest.raises(ValueError):
        compute_fuel_percentage(-10, 19000)
    with pytest.raises(ValueError):
        compute_fuel_percentage(20000, 19000)

    # 2400 kg/hr * 1.5 hr = 3600 kg
    assert compute_fuel_consumed(2400, 5400) == 3600.0
    assert compute_endurance_seconds(8000, 2400) == 12000.0  # 3h 20m
    assert compute_range_nm(12000.0, 450.0) == 1500.0

    assert classify_fuel_status(42.1, 12000) == FuelStatus.NOMINAL
    assert classify_fuel_status(30.0, 6000) == FuelStatus.CAUTION
    assert classify_fuel_status(15.0, 3000) == FuelStatus.LOW
    assert classify_fuel_status(5.0, 1200) == FuelStatus.CRITICAL
    assert classify_fuel_status(None, None) == FuelStatus.UNKNOWN


def test_real_aircraft_missing_fuel_remains_unavailable() -> None:
    perf = PerformanceRegistry()
    real_ac = AircraftState(
        identity=AircraftIdentity(aircraft_id="real-1", icao24="800fff", callsign="AIC102"),
        position=AircraftPosition(latitude=17.4, longitude=78.5, groundspeed_kts=460),
        fuel=AircraftFuel(),
        source=AircraftSource.REAL,
    )
    fuel_state = build_fuel_state(real_ac, perf)
    assert fuel_state.fuel_remaining_kg is None
    assert fuel_state.fuel_percentage is None
    assert fuel_state.fuel_status == FuelStatus.UNKNOWN
    assert fuel_state.data_source == FuelDataSource.UNAVAILABLE


def test_performance_and_fuel_api_endpoints() -> None:
    # List default illustrative performance type
    types_res = client.get("/api/performance/aircraft-types")
    assert types_res.status_code == 200
    assert types_res.json()["total"] >= 1

    # Register a new illustrative config
    new_cfg = {
        "aircraft_type": "REGIONAL_PROP_SIM",
        "model": "Illustrative Turboprop",
        "fuel_capacity_kg": 4500,
        "cruise_speed_kts": 280,
        "maximum_speed_kts": 300,
        "typical_cruise_altitude_ft": 25000,
        "fuel_flow_cruise_kg_per_hour": 700,
        "source": "skyguard_illustrative",
        "configuration_type": "SIMULATED",
    }
    post_res = client.post("/api/performance/aircraft-types", json=new_cfg)
    assert post_res.status_code == 201
    assert client.post("/api/performance/aircraft-types", json=new_cfg).status_code == 409

    # Get SG302 performance & derived fuel state
    perf_res = client.get("/api/aircraft/SG302/performance")
    assert perf_res.status_code == 200
    assert perf_res.json()["aircraft_type"] == "NARROWBODY_ILLUSTRATIVE"

    fuel_res = client.get("/api/aircraft/SG302/fuel")
    assert fuel_res.status_code == 200
    f = fuel_res.json()
    assert f["fuel_remaining_kg"] == 8000.0
    assert f["fuel_capacity_kg"] == 19000.0
    assert f["fuel_percentage"] == 42.1
    assert f["data_source"] == "SIMULATED"
    assert f["fuel_status"] == "NOMINAL"

    # Calculate route fuel for SG302 over VOHS->VIDP (~684 NM)
    calc_res = client.post(
        "/api/aircraft/SG302/fuel/calculate",
        json={"distance_nm": 684.0, "reserve_minutes": 45},
    )
    assert calc_res.status_code == 200
    c = calc_res.json()
    assert c["data_source"] == "ESTIMATED"
    assert c["estimated_trip_fuel_kg"] > 3500
    assert c["reserve_fuel_kg"] == 1800.0
    assert c["sufficient_estimated_fuel"] is True
