"""Unit tests for Phase 1B Aircraft State Engine models, registry, and API."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.models.aircraft import (
    AircraftFlight,
    AircraftFuel,
    AircraftIdentity,
    AircraftPosition,
    AircraftSource,
    AircraftState,
    CreateSimulatedAircraftRequest,
    FlightPhase,
    FlightStatus,
    UpdateAircraftStateRequest,
)
from app.main import app
from app.simulation.aircraft_registry import (
    AircraftRegistry,
    DuplicateAircraftError,
    ImmutableSourceError,
    InvalidAirportReferenceError,
)

client = TestClient(app)


def test_fuel_validation_rejects_excess() -> None:
    with pytest.raises(ValidationError):
        AircraftFuel(fuel_capacity_kg=10000, fuel_remaining_kg=12000)


def test_position_validation_bounds() -> None:
    # Legitimate ground / below-sea-level state allowed
    ok = AircraftPosition(
        latitude=31.0, longitude=35.0, altitude_ft=-100.0, groundspeed_kts=0.0, heading_deg=90.0
    )
    assert ok.groundspeed_kts == 0.0

    with pytest.raises(ValidationError):
        AircraftPosition(latitude=95.0, longitude=0.0)
    with pytest.raises(ValidationError):
        AircraftPosition(latitude=0.0, longitude=0.0, heading_deg=400.0)
    with pytest.raises(ValidationError):
        AircraftPosition(latitude=0.0, longitude=0.0, groundspeed_kts=-10.0)


def test_registry_sg302_and_source_separation() -> None:
    reg = AircraftRegistry()
    sg302 = reg.seed_initial_sg302()
    assert sg302 is not None
    assert sg302.identity.callsign == "SG302"
    assert sg302.flight.origin_icao == "VOHS"
    assert sg302.flight.destination_icao == "VIDP"
    assert sg302.position.altitude_ft == 35000.0
    assert sg302.position.groundspeed_kts == 450.0
    assert sg302.fuel.fuel_remaining_kg == 8000.0
    assert sg302.source == AircraftSource.SIMULATED

    # Duplicate ID rejected
    with pytest.raises(DuplicateAircraftError):
        reg.register(sg302)

    # Incomplete REAL aircraft observation accepted without fuel
    real_obs = AircraftState(
        identity=AircraftIdentity(aircraft_id="real-800abc", icao24="800abc", callsign="AIC500"),
        position=AircraftPosition(latitude=17.4, longitude=78.5),
        fuel=AircraftFuel(),  # unavailable for real traffic
        flight=AircraftFlight(flight_phase=FlightPhase.UNKNOWN, flight_status=FlightStatus.ACTIVE),
        source=AircraftSource.REAL,
    )
    reg.upsert_real_observation(real_obs)
    assert reg.get_by_icao24("800abc") is not None

    # Cannot modify or delete REAL observation
    with pytest.raises(ImmutableSourceError):
        reg.update_state("real-800abc", UpdateAircraftStateRequest())
    with pytest.raises(ImmutableSourceError):
        reg.remove("real-800abc")

    # Cannot overwrite SIMULATED aircraft with REAL observation
    spoof_real = real_obs.model_copy(
        update={
            "identity": AircraftIdentity(
                aircraft_id="spoof", icao24="sim302", callsign="SPOOF"
            )
        }
    )
    with pytest.raises(ImmutableSourceError):
        reg.upsert_real_observation(spoof_real)


def test_registry_rejects_invalid_airport_reference() -> None:
    reg = AircraftRegistry()
    bad_req = CreateSimulatedAircraftRequest(
        identity=AircraftIdentity(aircraft_id="BAD1", icao24="bad001", callsign="BAD1"),
        flight=AircraftFlight(origin_icao="ZZZZ", destination_icao="VOHS"),
    )
    with pytest.raises(InvalidAirportReferenceError):
        reg.create_simulated(bad_req)


def test_aircraft_api_crud_and_filtering() -> None:
    # Initial SG302 must be listed
    list_res = client.get("/api/aircraft?source=SIMULATED")
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert any(a["identity"]["callsign"] == "SG302" for a in items)

    # Create simulated aircraft
    create_payload = {
        "identity": {
            "aircraft_id": "TEST901",
            "icao24": "tst901",
            "callsign": "SG901",
            "aircraft_type": "NARROWBODY_ILLUSTRATIVE",
        },
        "position": {
            "latitude": 17.24,
            "longitude": 78.43,
            "altitude_ft": 28000,
            "groundspeed_kts": 420,
            "heading_deg": 180,
        },
        "fuel": {
            "fuel_capacity_kg": 18000,
            "fuel_remaining_kg": 9000,
        },
        "flight": {
            "origin_icao": "VOHS",
            "destination_icao": "VOBL",
            "flight_phase": "CRUISE",
            "flight_status": "ACTIVE",
        },
    }
    created = client.post("/api/aircraft", json=create_payload)
    assert created.status_code == 201
    assert created.json()["source"] == "SIMULATED"

    # Duplicate returns 409
    dup = client.post("/api/aircraft", json=create_payload)
    assert dup.status_code == 409

    # Update state
    patch_res = client.patch(
        "/api/aircraft/TEST901/state",
        json={"position": {"altitude_ft": 31000, "groundspeed_kts": 440}},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["position"]["altitude_ft"] == 31000

    # Delete simulated aircraft
    del_res = client.delete("/api/aircraft/TEST901")
    assert del_res.status_code == 204
    assert client.get("/api/aircraft/TEST901").status_code == 404
