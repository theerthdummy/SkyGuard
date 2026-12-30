"""Phase 10B tests for Fleet Manager & Aircraft Configuration."""

import pytest
from fastapi.testclient import TestClient

from app.api.routes.simulations import manager as sim_manager
from app.fleet.catalogue import search_catalogue
from app.fleet.models import (
    AircraftCharacteristics,
    CreateFleetAircraftRequest,
    ProvenanceStatus,
    UpdateFleetAircraftRequest,
)
from app.fleet.repository import (
    DuplicateRegistrationError,
    FleetRepository,
    validate_fleet_config,
)
from app.main import app


def test_catalogue_contains_all_requested_families_without_fabricated_specs():
    for q in ("A320", "A321", "A330", "A350", "A380", "737", "747", "757", "767", "777", "787", "ATR 42", "ATR 72", "E170", "E175", "E190", "E195", "172", "208", "King Air", "CRJ", "Dash 8"):
        res = search_catalogue(q=q)
        assert len(res) >= 1, f"Missing catalogue model for query '{q}'"
        # Detailed variant weights must remain UNKNOWN, never fabricated zeros
        assert res[0].specs["max_takeoff_weight_kg"].status == ProvenanceStatus.UNKNOWN
        assert res[0].specs["max_takeoff_weight_kg"].value is None


def test_fleet_repository_crud_persistence_validation_and_dedup(tmp_path):
    db_file = tmp_path / "fleet.db"
    repo = FleetRepository(db_path=db_file)

    # Create catalogue-backed aircraft with unknown specs preserved
    ac = repo.create(
        CreateFleetAircraftRequest(
            registration="VT-T01",
            callsign="TST101",
            manufacturer="Airbus",
            model="A320",
            category="Narrowbody",
            engine_count=2,
            engine_type="Turbofan",
            catalogue_id="airbus-a320",
        )
    )
    assert ac.registration == "VT-T01"
    assert ac.characteristics.max_takeoff_weight_kg is None
    assert ac.provenance["engine_count"].status == ProvenanceStatus.VERIFIED
    assert ac.provenance["max_takeoff_weight_kg"].status == ProvenanceStatus.UNKNOWN

    # Duplicate registration rejected
    with pytest.raises(DuplicateRegistrationError):
        repo.create(
            CreateFleetAircraftRequest(
                registration="vt-t01",
                manufacturer="Boeing",
                model="737",
            )
        )

    # Invalid weight ordering rejected
    bad_val = validate_fleet_config(
        CreateFleetAircraftRequest(
            manufacturer="Test",
            model="Bad",
            characteristics=AircraftCharacteristics(
                max_takeoff_weight_kg=50000,
                max_landing_weight_kg=60000,
            ),
        )
    )
    assert bad_val.valid is False

    # Update & duplicate
    updated = repo.update(
        ac.aircraft_id,
        UpdateFleetAircraftRequest(fleet_group="Domestic", callsign="TST202"),
    )
    assert updated.fleet_group == "Domestic"
    assert updated.callsign == "TST202"

    dup = repo.duplicate(ac.aircraft_id, new_registration="VT-T02")
    assert dup.aircraft_id != ac.aircraft_id
    assert dup.registration == "VT-T02"

    # Simulated backend restart persistence
    repo2 = FleetRepository(db_path=db_file)
    assert repo2.summary().total_aircraft == 2
    assert len(repo2.list_all(q="VT-T02")) == 1
    assert repo2.delete(dup.aircraft_id) is True


def test_fleet_api_and_active_simulation_delete_protection():
    client = TestClient(app)

    r_cat = client.get("/api/fleet/catalogue", params={"q": "A320"})
    assert r_cat.status_code == 200
    assert len(r_cat.json()) >= 1

    # Create a custom aircraft matching active SG302 id to test delete protection
    r_create = client.post(
        "/api/fleet/aircraft",
        json={
            "aircraft_id": "SG302",
            "registration": "VT-PROT-TEST",
            "manufacturer": "Custom",
            "model": "TestJet",
            "is_custom": True,
        },
    )
    # Clean up if left from prior run
    if r_create.status_code == 422 or r_create.status_code == 409:
        client.delete("/api/fleet/aircraft/SG302")
        r_create = client.post(
            "/api/fleet/aircraft",
            json={
                "aircraft_id": "SG302",
                "registration": "VT-PROT-TEST",
                "manufacturer": "Custom",
                "model": "TestJet",
                "is_custom": True,
            },
        )
    assert r_create.status_code == 201

    # Start sim-sg302 -> deletion MUST be blocked with 409
    inst = sim_manager.get("sim-sg302")
    inst.start()
    r_block = client.delete("/api/fleet/aircraft/SG302")
    assert r_block.status_code == 409

    # Stop sim-sg302 -> deletion succeeds & leaves zero test pollution
    inst.stop()
    inst.reset()
    r_del = client.delete("/api/fleet/aircraft/SG302")
    assert r_del.status_code == 200
