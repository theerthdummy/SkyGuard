"""Phase 10E tests: OpenSky Trino historical provider, normalization, dedup & replay."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.routes import historical as hist_routes
from app.database.track_repository import TrackRepository
from app.historical.models import HistoricalImportStatus, HistoricalQueryRequest
from app.historical.provider import OpenSkyTrinoProvider, normalize_historical_row
from app.historical.repository import HistoricalImportRepository
from app.main import app
from app.models.replay import TrackDataOrigin


def test_historical_row_normalization_and_validation():
    pt = normalize_historical_row(
        {
            "time": 1700000000,
            "icao24": "800c4d",
            "callsign": "AIC101 ",
            "lat": 17.24,
            "lon": 78.43,
            "baroaltitude": 10000.0,
            "velocity": 220.0,
            "heading": 355.0,
            "vertrate": 0.0,
            "onground": False,
        }
    )
    assert pt is not None
    assert pt.data_origin == TrackDataOrigin.REAL
    assert pt.source == "opensky_trino"
    assert pt.aircraft_id == "AIC101"
    assert pt.source_timestamp.tzinfo == timezone.utc

    # Malformed coords or missing time rejected cleanly
    assert normalize_historical_row({"time": 1700000000, "icao24": "abc", "lat": 99.0, "lon": 78.0}) is None
    assert normalize_historical_row({"time": None, "icao24": "abc", "lat": 17.0, "lon": 78.0}) is None


def test_historical_unconfigured_status_preview_and_import():
    client = TestClient(app)

    r_status = client.get("/api/historical/status")
    assert r_status.status_code == 200
    assert r_status.json()["configured"] is False
    assert r_status.json()["status"] == "unconfigured"
    # Never expose credentials
    assert "password" not in r_status.json()

    # Cross-year custom UTC range accepted (no arbitrary 7-day cap)
    r_prev = client.post(
        "/api/historical/query/preview",
        json={
            "icao24": "800c4d",
            "start_utc": "2024-12-30T10:00:00Z",
            "end_utc": "2025-01-15T12:00:00Z",
            "limit": 500,
        },
    )
    assert r_prev.status_code == 200
    assert "state_vectors_data4" in r_prev.json()["sql_preview"]
    assert r_prev.json()["provider_configured"] is False

    # end <= start rejected with 422
    r_bad = client.post(
        "/api/historical/query/preview",
        json={
            "icao24": "800c4d",
            "start_utc": "2025-01-15T12:00:00Z",
            "end_utc": "2025-01-15T10:00:00Z",
        },
    )
    assert r_bad.status_code == 422

    # Import returns 503 when credentials are missing (never fabricates tracks)
    r_imp = client.post(
        "/api/historical/import",
        json={
            "icao24": "800c4d",
            "start_utc": "2025-01-01T00:00:00Z",
            "end_utc": "2025-01-01T01:00:00Z",
        },
    )
    assert r_imp.status_code == 503


def test_mocked_provider_partial_import_and_dedup(tmp_path, monkeypatch):
    def fake_exec(_sql, _req):
        return [
            {"time": 1735689600, "icao24": "a1b2c3", "callsign": "TST99", "lat": 17.2, "lon": 78.4, "baroaltitude": 9000},
            {"time": 1735689660, "icao24": "a1b2c3", "callsign": "TST99", "lat": 17.3, "lon": 78.4, "baroaltitude": 9500},
            {"time": 1735689720, "icao24": "a1b2c3", "callsign": "TST99", "lat": 999.0, "lon": 78.4},  # malformed
        ]

    tmp_tracks = TrackRepository(db_path=tmp_path / "trk.db")
    tmp_imports = HistoricalImportRepository(db_path=tmp_path / "imp.db")
    fake_provider = OpenSkyTrinoProvider(executor=fake_exec)

    monkeypatch.setattr(hist_routes, "historical_provider", fake_provider)
    monkeypatch.setattr(hist_routes, "track_repo", tmp_tracks)
    monkeypatch.setattr(hist_routes, "import_repo", tmp_imports)

    client = TestClient(app)
    payload = {
        "icao24": "a1b2c3",
        "start_utc": "2025-01-01T00:00:00Z",
        "end_utc": "2025-01-01T01:00:00Z",
    }
    r1 = client.post("/api/historical/import", json=payload)
    assert r1.status_code == 200
    body = r1.json()
    assert body["status"] == HistoricalImportStatus.PARTIAL.value
    assert body["accepted_records"] == 2
    assert body["rejected_records"] == 1

    # Duplicate import rejected with 409
    r2 = client.post("/api/historical/import", json=payload)
    assert r2.status_code == 409

    # Imported real track queryable via /api/historical/flights
    fl = client.get("/api/historical/flights").json()
    assert len(fl) == 1
    assert fl[0]["data_origin"] == "REAL"
    assert fl[0]["aircraft_id"] == "TST99"
