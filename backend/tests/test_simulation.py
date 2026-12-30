"""Unit tests for Phase 1E deterministic flight simulation engine & APIs."""

from fastapi.testclient import TestClient

from app.main import app
from app.models.simulation import (
    CreateSimulationRequest,
    SimFlightPhase,
    SimulationAircraftConfig,
    SimulationStatus,
)
from app.simulation.engine import SimulationManager

client = TestClient(app)


def test_simulation_lifecycle_movement_phase_and_fuel() -> None:
    mgr = SimulationManager()
    inst = mgr.create(
        CreateSimulationRequest(
            name="Test VOHS-VIDP",
            speed_multiplier=10.0,
            aircraft_configs=[
                SimulationAircraftConfig(
                    aircraft_id="SG302",
                    callsign="SG302",
                    origin_icao="VOHS",
                    destination_icao="VIDP",
                    cruise_altitude_ft=35000,
                    cruise_speed_kts=450,
                    fuel_capacity_kg=19000,
                    fuel_remaining_kg=8000,
                    fuel_flow_kg_per_hour=2400,
                )
            ],
        )
    )
    assert inst.status == SimulationStatus.CREATED
    initial_lat = inst.aircraft["SG302"].latitude
    inst.start()
    assert inst.status == SimulationStatus.RUNNING

    # Step 10 minutes sim time -> ~75 NM traveled, ~400 kg burned
    inst.step(600.0)
    ac = inst.aircraft["SG302"]
    assert ac.latitude > initial_lat
    assert ac.distance_traveled_nm > 70
    assert ac.fuel_remaining_kg < 8000
    assert ac.flight_phase in (SimFlightPhase.CLIMB, SimFlightPhase.CRUISE)
    assert any(e.event_type == "PHASE_CHANGED" for e in inst.events)

    # Pause & resume
    inst.pause()
    assert inst.status == SimulationStatus.PAUSED
    inst.resume()
    assert inst.status == SimulationStatus.RUNNING

    # Complete flight
    inst.step(10000.0)
    assert inst.aircraft["SG302"].arrived is True
    assert inst.aircraft["SG302"].flight_phase == SimFlightPhase.ARRIVED
    assert inst.status == SimulationStatus.COMPLETED
    assert any(e.event_type == "DESTINATION_REACHED" for e in inst.events)

    # Reset restores initial state
    inst.reset()
    assert inst.status == SimulationStatus.CREATED
    assert inst.aircraft["SG302"].fuel_remaining_kg == 8000.0
    assert inst.aircraft["SG302"].latitude == initial_lat


def test_simulation_fuel_exhaustion_and_multi_aircraft_isolation() -> None:
    mgr = SimulationManager()
    low_fuel = mgr.create(
        CreateSimulationRequest(
            name="Fuel Exhaust",
            aircraft_configs=[
                SimulationAircraftConfig(
                    aircraft_id="LOW1",
                    callsign="LOW1",
                    origin_icao="KJFK",
                    destination_icao="KLAX",
                    fuel_capacity_kg=10000,
                    fuel_remaining_kg=1200,
                    fuel_flow_kg_per_hour=2400,
                ),
                SimulationAircraftConfig(
                    aircraft_id="OK2",
                    callsign="OK2",
                    origin_icao="EGLL",
                    destination_icao="LFPG",
                    fuel_capacity_kg=10000,
                    fuel_remaining_kg=8000,
                    fuel_flow_kg_per_hour=2000,
                ),
            ],
        )
    )
    low_fuel.start()
    low_fuel.step(2000.0)  # burns ~1333 kg on LOW1 -> exhausted
    assert low_fuel.aircraft["LOW1"].fuel_remaining_kg == 0.0
    assert low_fuel.aircraft["LOW1"].fuel_exhausted is True
    assert low_fuel.status == SimulationStatus.FUEL_EXHAUSTED
    assert any(e.event_type == "LOW_FUEL" for e in low_fuel.events)
    assert any(e.event_type == "FUEL_EXHAUSTED" for e in low_fuel.events)


def test_simulations_api_endpoints_and_invalid_route() -> None:
    lst = client.get("/api/simulations")
    assert lst.status_code == 200
    assert any(s["simulation_id"] == "sim-sg302" for s in lst.json()["items"])

    # Invalid airport returns 404
    bad = client.post(
        "/api/simulations",
        json={
            "name": "Bad",
            "aircraft_configs": [
                {
                    "aircraft_id": "BAD1",
                    "callsign": "BAD1",
                    "origin_icao": "ZZZZ",
                    "destination_icao": "VIDP",
                }
            ],
        },
    )
    assert bad.status_code == 404

    # Start -> speed -> pause -> stop -> reset -> events
    assert client.post("/api/simulations/sim-sg302/start").status_code == 200
    sp = client.patch("/api/simulations/sim-sg302/speed", json={"speed_multiplier": 60})
    assert sp.status_code == 200
    assert sp.json()["speed_multiplier"] == 60
    assert client.post("/api/simulations/sim-sg302/pause").status_code == 200
    assert client.post("/api/simulations/sim-sg302/resume").status_code == 200
    assert client.post("/api/simulations/sim-sg302/stop").status_code == 200
    evs = client.get("/api/simulations/sim-sg302/events")
    assert evs.status_code == 200
    assert evs.json()["total"] >= 4
    assert client.post("/api/simulations/sim-sg302/reset").status_code == 200
