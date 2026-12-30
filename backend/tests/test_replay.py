"""Phase 7 tests for TrackRepository, TrackRecorder, ReplayEngine & /api/replay APIs."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.database.track_repository import TrackRepository
from app.main import app
from app.models.monitoring import EventCategory, EventDataOrigin, MonitoringEvent
from app.models.replay import (
    PLAYBACK_SPEEDS,
    AircraftTrackPoint,
    ReplayPlaybackStatus,
    TrackDataOrigin,
)
from app.models.simulation import SimFlightPhase, SimulatedAircraftState
from app.models.traffic import LiveTrafficAircraft
from app.replay.replay_engine import ReplayEngine
from app.replay.track_recorder import TrackRecorder


def _make_pt(
    offset_sec: float,
    lat: float,
    lon: float,
    alt: float = 35000.0,
    gs: float = 450.0,
    hdg: float = 10.0,
    origin: TrackDataOrigin = TrackDataOrigin.SIMULATED,
    aid: str = "SG302",
    sim_id: str | None = "sim-test",
    base: datetime | None = None,
) -> AircraftTrackPoint:
    t0 = base or datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    ts = t0 + timedelta(seconds=offset_sec)
    return AircraftTrackPoint(
        aircraft_id=aid,
        simulation_id=sim_id,
        data_origin=origin,
        latitude=lat,
        longitude=lon,
        altitude_ft=alt,
        groundspeed_kts=gs,
        heading_deg=hdg,
        flight_phase="CRUISE",
        recorded_at=ts,
        source_timestamp=ts,
        source="simulation_engine" if origin == TrackDataOrigin.SIMULATED else "opensky",
    )


def test_track_repository_dedup_persistence_and_sampling(tmp_path):
    db_file = tmp_path / "tracks.db"
    repo = TrackRepository(db_path=db_file)

    pts = [_make_pt(i * 10, 17.2 + i * 0.05, 78.4 + i * 0.02) for i in range(25)]
    inserted = repo.record_points(pts)
    assert inserted == 25

    # Duplicates are ignored cleanly
    assert repo.record_points(pts[:5]) == 0
    assert repo.count_all() == 25

    # Simulated backend restart (new repo instance on same DB file)
    repo2 = TrackRepository(db_path=db_file)
    assert repo2.count_all() == 25

    flights = repo2.list_flights(data_origin=TrackDataOrigin.SIMULATED)
    assert len(flights) == 1
    assert flights[0].point_count == 25
    assert flights[0].duration_seconds == 240.0

    # Sampling respects max_points and retains exact final point
    sampled, total, step = repo2.get_track("SG302", simulation_id="sim-test", max_points=10)
    assert total == 25
    assert step >= 2
    assert sampled[-1].latitude == pts[-1].latitude


def test_track_recorder_sampling_and_real_sim_separation(tmp_path):
    repo = TrackRepository(db_path=tmp_path / "rec.db")
    recorder = TrackRecorder(
        repo,
        sim_sample_interval_seconds=60.0,
        real_sample_interval_seconds=60.0,
    )

    sim_ac = SimulatedAircraftState(
        aircraft_id="SG302",
        callsign="SG302",
        route_id="r1",
        origin_icao="VOHS",
        destination_icao="VIDP",
        latitude=17.24,
        longitude=78.43,
        altitude_ft=10000.0,
        groundspeed_kts=300.0,
        heading_deg=358.0,
        vertical_rate_fpm=1500.0,
        flight_phase=SimFlightPhase.CLIMB,
        current_waypoint_index=0,
        total_waypoints=2,
        distance_traveled_nm=10.0,
        distance_remaining_nm=650.0,
        total_distance_nm=660.0,
        progress_pct=5.0,
        fuel_capacity_kg=19000.0,
        fuel_remaining_kg=8000.0,
        fuel_flow_kg_per_hour=2400.0,
        fuel_percentage=42.1,
    )
    t0 = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    assert recorder.record_simulated("sim-1", [sim_ac], now_utc=t0) == 1
    # Within sample interval & same phase -> skipped
    assert recorder.record_simulated("sim-1", [sim_ac], now_utc=t0 + timedelta(seconds=2)) == 0
    # Phase change triggers recording immediately
    sim_ac.flight_phase = SimFlightPhase.CRUISE
    assert recorder.record_simulated("sim-1", [sim_ac], now_utc=t0 + timedelta(seconds=3)) == 1

    real_ac = LiveTrafficAircraft(
        icao24="abc123",
        callsign="AIC101",
        latitude=28.5,
        longitude=77.1,
        baro_altitude_ft=34000.0,
        velocity_kts=460.0,
        true_track_deg=290.0,
        last_updated=t0,
        source="REAL",
        provider="opensky",
    )
    assert recorder.record_real_batch([real_ac], now_utc=t0) == 1

    assert len(repo.list_flights(data_origin=TrackDataOrigin.REAL)) == 1
    assert len(repo.list_flights(data_origin=TrackDataOrigin.SIMULATED)) == 1


def test_replay_engine_interpolation_gaps_speeds_and_events():
    engine = ReplayEngine(sim_gap_threshold_seconds=60.0, active_event_window_seconds=5.0)
    t0 = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)

    # Empty track handled gracefully
    empty = engine.load("NONE", [])
    assert empty.status == ReplayPlaybackStatus.IDLE
    assert empty.position is None

    # Single-point track handled gracefully
    single = engine.load("ONE", [_make_pt(0, 17.2, 78.4, base=t0)])
    assert single.point_count == 1
    assert single.position is not None
    assert single.position.is_interpolated is False
    ended = engine.play()
    assert ended.status == ReplayPlaybackStatus.ENDED

    # Multi-point track with a gap between t=20s and t=200s
    pts = [
        _make_pt(0, 17.0, 78.0, alt=1000.0, hdg=350.0, base=t0),
        _make_pt(20, 17.2, 78.2, alt=3000.0, hdg=10.0, base=t0),
        _make_pt(200, 18.0, 79.0, alt=20000.0, hdg=20.0, base=t0),
    ]
    evs = [
        MonitoringEvent(
            event_id="e1",
            event_type=EventCategory.SIMULATION_STARTED,
            source_module="simulation_engine",
            aircraft_id="SG302",
            simulation_id="sim-test",
            title="SIMULATION STARTED",
            description="Started",
            event_timestamp=t0,
            data_origin=EventDataOrigin.SIMULATED,
        ),
        MonitoringEvent(
            event_id="e2",
            event_type=EventCategory.FLIGHT_PHASE_CHANGE,
            source_module="simulation_engine",
            aircraft_id="SG302",
            simulation_id="sim-test",
            title="PHASE CHANGED",
            description="Reached cruise",
            event_timestamp=t0 + timedelta(seconds=200),
            data_origin=EventDataOrigin.SIMULATED,
        ),
    ]
    engine.load("SG302", pts, evs)

    # All allowed playback speeds accepted
    for spd in PLAYBACK_SPEEDS:
        assert engine.set_speed(spd).speed_multiplier == spd

    with pytest.raises(ValueError):
        engine.set_speed(999.0)

    # Interpolated midpoint between t=0 and t=20 (shortest-arc heading 350 -> 10 => 0)
    mid = engine.seek(t0 + timedelta(seconds=10))
    assert mid.position.is_interpolated is True
    assert mid.position.in_gap is False
    assert mid.position.heading_deg == 0.0
    assert mid.position.altitude_ft == 2000.0

    # Inside gap (t=100) -> holds p1 without interpolating across missing data
    gap_st = engine.seek(t0 + timedelta(seconds=100))
    assert gap_st.position.in_gap is True
    assert gap_st.position.is_interpolated is False
    assert gap_st.position.latitude == 17.2

    # Step forward / backward lands on exact observations
    fwd = engine.step_forward()
    assert fwd.position.latitude == 18.0
    assert fwd.position.is_interpolated is False
    assert len(fwd.active_events) == 1
    assert fwd.active_events[0].event_id == "e2"
    assert len(fwd.past_events) == 1

    bwd = engine.step_backward()
    assert bwd.position.latitude == 17.2

    # Seek beyond end clamps strictly (never extrapolates)
    clamped = engine.seek(t0 + timedelta(seconds=9999))
    assert clamped.position.latitude == 18.0
    assert clamped.progress_pct == 100.0

    # Stop hides position cleanly
    stopped = engine.stop()
    assert stopped.status == ReplayPlaybackStatus.STOPPED
    assert stopped.position is None


def test_replay_api_endpoints():
    client = TestClient(app)

    r_avail = client.get("/api/replay/availability")
    assert r_avail.status_code == 200
    body = r_avail.json()
    assert "has_recorded_data" in body
    assert "flights" in body

    r_flights = client.get("/api/replay/flights")
    assert r_flights.status_code == 200

    r_missing = client.get("/api/replay/flights/DOESNOTEXIST/summary")
    assert r_missing.status_code == 404

    r_track = client.get("/api/replay/flights/DOESNOTEXIST/track")
    assert r_track.status_code == 200
    assert r_track.json()["points"] == []

    r_load = client.post(
        "/api/replay/session/load",
        json={"aircraft_id": "DOESNOTEXIST"},
    )
    assert r_load.status_code == 200
    assert r_load.json()["status"] == "IDLE"

    r_bad_speed = client.patch(
        "/api/replay/session/speed",
        json={"speed_multiplier": 123.0},
    )
    assert r_bad_speed.status_code == 422

    r_bad_action = client.post("/api/replay/session/warp")
    assert r_bad_action.status_code == 400
