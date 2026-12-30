"""Unit tests for Phase 1C Navigation Engine & geospatial utilities."""

import pytest
from fastapi.testclient import TestClient

from app.aviation.geo import (
    destination_point,
    final_bearing_deg,
    great_circle_distance_nm,
    haversine_distance_nm,
    initial_bearing_deg,
    interpolate_great_circle,
    km_to_nm,
    nm_to_km,
)
from app.aviation.navigation_engine import calculate_eta_seconds
from app.main import app

client = TestClient(app)


def test_geo_reference_distances_and_conversions() -> None:
    # VOHS (Hyderabad) -> VIDP (Delhi) ~ 680 NM (~1260 km)
    d_hyd_del = haversine_distance_nm(17.2403, 78.4294, 28.5665, 77.1031)
    gc_hyd_del = great_circle_distance_nm(17.2403, 78.4294, 28.5665, 77.1031)
    assert 670 <= d_hyd_del <= 690
    assert abs(d_hyd_del - gc_hyd_del) < 0.5

    # EGLL (London) -> LFPG (Paris) ~ 188 NM (~348 km)
    d_lhr_cdg = great_circle_distance_nm(51.47, -0.4543, 49.0097, 2.5479)
    assert 180 <= d_lhr_cdg <= 198

    # KJFK (New York) -> KLAX (Los Angeles) ~ 2145 NM (~3973 km)
    d_jfk_lax = great_circle_distance_nm(40.6413, -73.7781, 33.9416, -118.4085)
    assert 2120 <= d_jfk_lax <= 2170

    assert abs(km_to_nm(nm_to_km(100.0)) - 100.0) < 1e-9


def test_bearing_and_destination_round_trip() -> None:
    brg = initial_bearing_deg(17.2403, 78.4294, 28.5665, 77.1031)
    fbrg = final_bearing_deg(17.2403, 78.4294, 28.5665, 77.1031)
    assert 350 <= brg <= 358
    assert 349 <= fbrg <= 358

    dest_lat, dest_lon = destination_point(17.2403, 78.4294, brg, 683.0)
    assert abs(dest_lat - 28.5665) < 0.1
    assert abs(dest_lon - 77.1031) < 0.1


def test_invalid_coordinates_and_zero_groundspeed() -> None:
    with pytest.raises(ValueError):
        haversine_distance_nm(95.0, 0.0, 10.0, 10.0)
    assert calculate_eta_seconds(500.0, 0.0) is None
    assert calculate_eta_seconds(500.0, None) is None
    assert calculate_eta_seconds(450.0, 450.0) == 3600.0


def test_antimeridian_route_interpolation_splits_segments() -> None:
    segments = interpolate_great_circle(0.0, 170.0, 0.0, -170.0, num_points=20)
    assert len(segments) >= 2
    d = great_circle_distance_nm(0.0, 170.0, 0.0, -170.0)
    assert 1190 <= d <= 1210


def test_navigation_api_direct_multi_waypoint_and_aircraft_assignment() -> None:
    # Direct VOHS -> VIDP assigned to SG302
    res = client.post(
        "/api/navigation/routes",
        json={
            "origin_icao": "VOHS",
            "destination_icao": "VIDP",
            "aircraft_id": "SG302",
            "groundspeed_kts": 450,
        },
    )
    assert res.status_code == 201
    route = res.json()
    assert route["is_geometric_direct_only"] is True
    assert 670 <= route["total_distance_nm"] <= 695
    assert route["estimated_duration_seconds"] is not None
    route_id = route["route_id"]

    # Retrieve full route & summary
    assert client.get(f"/api/navigation/routes/{route_id}").status_code == 200
    summary = client.get(f"/api/navigation/routes/{route_id}/summary")
    assert summary.status_code == 200
    assert summary.json()["waypoint_count"] == 2

    # Aircraft navigation status reflects assigned route without movement
    nav_status = client.get("/api/navigation/aircraft/SG302")
    assert nav_status.status_code == 200
    assert nav_status.json()["route_id"] == route_id
    assert nav_status.json()["distance_remaining_nm"] > 600

    # Multi-waypoint route (KJFK -> user WP -> KLAX)
    mw = client.post(
        "/api/navigation/routes",
        json={
            "origin_icao": "KJFK",
            "destination_icao": "KLAX",
            "intermediate_waypoints": [
                {"identifier": "MIDUS", "latitude": 39.0, "longitude": -96.0}
            ],
            "groundspeed_kts": 480,
        },
    )
    assert mw.status_code == 201
    assert len(mw.json()["waypoints"]) == 3
    assert len(mw.json()["segments"]) == 2

    # Missing airport returns 404
    missing = client.post(
        "/api/navigation/routes",
        json={"origin_icao": "ZZZZ", "destination_icao": "VIDP"},
    )
    assert missing.status_code == 404

    # Utility endpoints
    dist = client.post(
        "/api/navigation/calculate-distance",
        json={"lat1": 51.47, "lon1": -0.4543, "lat2": 49.0097, "lon2": 2.5479},
    )
    assert dist.status_code == 200
    assert 180 <= dist.json()["great_circle_nm"] <= 198

    brg = client.post(
        "/api/navigation/calculate-bearing",
        json={"lat1": 17.2403, "lon1": 78.4294, "lat2": 28.5665, "lon2": 77.1031},
    )
    assert brg.status_code == 200
    assert 350 <= brg.json()["initial_bearing_deg"] <= 358
