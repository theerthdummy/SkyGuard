"""Unit tests for Phase 6 Flight Monitoring & Operational Event Timeline."""

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.database.monitoring_repository import MonitoringRepository
from app.main import app
from app.models.monitoring import EventCategory, EventDataOrigin, MonitoringEvent

client = TestClient(app)


def test_monitoring_repository_dedup_filters_and_ordering(tmp_path: Path) -> None:
    repo = MonitoringRepository(db_path=tmp_path / "mon_test.db")
    t1 = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 25, 10, 5, 0, tzinfo=timezone.utc)

    ev1 = MonitoringEvent(
        event_id="ev-1",
        event_type=EventCategory.SIMULATION_STARTED,
        severity="INFO",
        source_module="simulation_engine",
        aircraft_id="SG302",
        title="Started",
        description="Sim started",
        event_timestamp=t1,
        data_origin=EventDataOrigin.SIMULATED,
    )
    ev2 = MonitoringEvent(
        event_id="ev-2",
        event_type=EventCategory.FUEL_WARNING,
        severity="HIGH",
        source_module="safety_engine",
        aircraft_id="REAL1",
        title="Fuel Check",
        description="Missing fuel info",
        event_timestamp=t2,
        data_origin=EventDataOrigin.REAL,
    )

    assert repo.record_event(ev1) is True
    # Duplicate ID ignored
    assert repo.record_event(ev1) is False
    assert repo.record_event(ev2) is True

    # Filter by origin
    real_only = repo.list_events(data_origin=EventDataOrigin.REAL)
    assert real_only.total == 1
    assert real_only.items[0].aircraft_id == "REAL1"

    # Chronological order
    asc = repo.list_events(order="asc")
    assert asc.items[0].event_id == "ev-1"
    assert asc.items[1].event_id == "ev-2"


def test_monitoring_api_endpoints_and_timeline() -> None:
    # Ensure at least one safety & recommendation event exist
    client.post("/api/decision-support/assess/SG302", json={})

    summary = client.get("/api/monitoring/summary")
    assert summary.status_code == 200
    s = summary.json()
    assert s["total_recorded_events"] >= 1
    assert "disclaimer" in s

    events = client.get("/api/monitoring/events?page=1&page_size=20")
    assert events.status_code == 200
    assert events.json()["total"] >= 1

    active = client.get("/api/monitoring/active-events")
    assert active.status_code == 200

    timeline = client.get("/api/monitoring/aircraft/SG302/timeline")
    assert timeline.status_code == 200
    assert timeline.json()["aircraft_id"] == "SG302"

    missing = client.get("/api/monitoring/events/non-existent-id")
    assert missing.status_code == 404
