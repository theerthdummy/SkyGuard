"""Phase 10F tests for Advanced Weather Visualization layer endpoints & providers."""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.weather import layers as wx_layers
from app.weather.models import CloudLayer, FreshnessStatus, WeatherFreshness, WeatherObservation

client = TestClient(app)


def _clear_caches() -> None:
    wx_layers._rv_cache._store.clear()
    wx_layers._station_cache._store.clear()


def _mock_observation(
    station_id: str,
    lat: float | None,
    lon: float | None,
    wind_dir: int | None = None,
    wind_spd: int | None = None,
    temp_c: float | None = None,
    cover: str | None = None,
) -> WeatherObservation:
    clouds = [CloudLayer(cover=cover, base_ft=3000)] if cover else []
    return WeatherObservation(
        station_id=station_id,
        observation_time=datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc),
        latitude=lat,
        longitude=lon,
        wind_direction_deg=wind_dir,
        wind_speed_kt=wind_spd,
        temperature_c=temp_c,
        cloud_layers=clouds,
        source="aviationweather.gov",
        freshness=WeatherFreshness(
            status=FreshnessStatus.FRESH,
            age_seconds=60,
        ),
    )


def test_layers_catalogue_and_status() -> None:
    resp = client.get("/api/weather/layers")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 5
    ids = [item["layer_id"] for item in body["layers"]]
    assert ids == ["precipitation", "advisories", "wind", "clouds", "temperature"]
    assert all(item["default_enabled"] is False for item in body["layers"])

    st = client.get("/api/weather/layers/precipitation/status")
    assert st.status_code == 200
    assert st.json()["layer_id"] == "precipitation"

    missing = client.get("/api/weather/layers/unknown_layer/status")
    assert missing.status_code == 404


def test_fetch_precipitation_layer_success_429_and_error() -> None:
    _clear_caches()

    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "host": "https://tilecache.rainviewer.com",
                "radar": {
                    "past": [
                        {"time": 1700000000, "path": "/v2/radar/1700000000"},
                    ]
                },
            },
        )

    res = asyncio.run(wx_layers.fetch_precipitation_layer(transport=httpx.MockTransport(ok_handler)))
    assert res["status"] == "ok"
    assert res["tile_url"] == "https://tilecache.rainviewer.com/v2/radar/1700000000/256/{z}/{x}/{y}/2/1_1.png"
    assert res["max_zoom"] == 7
    assert res["is_forecast"] is False
    assert res["observation_time"] is not None

    _clear_caches()

    def limit_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Too Many Requests")

    limited = asyncio.run(wx_layers.fetch_precipitation_layer(transport=httpx.MockTransport(limit_handler)))
    assert limited["status"] == "rate_limited"
    assert limited["tile_url"] is None

    _clear_caches()

    def err_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout")

    failed = asyncio.run(wx_layers.fetch_precipitation_layer(transport=httpx.MockTransport(err_handler)))
    assert failed["status"] == "unavailable"
    assert failed["tile_url"] is None


def test_fetch_station_observations_preserves_none_values() -> None:
    _clear_caches()
    obs_list = [
        _mock_observation("VOHS", 17.24, 78.43, wind_dir=270, wind_spd=12, temp_c=26.0, cover="SCT"),
        _mock_observation("VIDP", 28.56, 77.10, wind_dir=None, wind_spd=None, temp_c=14.0, cover=None),
        _mock_observation("NOCOORD", None, None, wind_dir=90, wind_spd=5, temp_c=20.0, cover="FEW"),
    ]
    fake_service = SimpleNamespace(
        provider=SimpleNamespace(fetch_metar=AsyncMock(return_value=(obs_list, None)))
    )

    raw = asyncio.run(wx_layers.fetch_station_observations_geojson(fake_service))
    assert raw["status"] == "ok"
    assert raw["count"] == 2
    by_id = {f["properties"]["station_id"]: f for f in raw["features"]}
    assert by_id["VIDP"]["properties"]["wind_speed_kt"] is None
    assert by_id["VIDP"]["properties"]["cloud_cover"] is None
    assert by_id["VIDP"]["properties"]["temperature_c"] == 14.0
    assert "NOCOORD" not in by_id


def test_weather_layer_api_routes_filter_missing_fields() -> None:
    _clear_caches()
    sample_raw = {
        "status": "ok",
        "source": "aviationweather.gov",
        "retrieved_at": "2026-12-28T17:00:00+00:00",
        "cached": False,
        "count": 2,
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [78.43, 17.24]},
                "properties": {
                    "station_id": "VOHS",
                    "wind_direction_deg": 270,
                    "wind_speed_kt": 12,
                    "cloud_cover": "SCT",
                    "temperature_c": 26.0,
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [77.10, 28.56]},
                "properties": {
                    "station_id": "VIDP",
                    "wind_direction_deg": None,
                    "wind_speed_kt": None,
                    "cloud_cover": None,
                    "temperature_c": 14.0,
                },
            },
        ],
    }

    with patch("app.api.routes.weather.fetch_station_observations_geojson", new=AsyncMock(return_value=sample_raw)):
        w = client.get("/api/weather/wind")
        assert w.status_code == 200
        assert w.json()["layer_id"] == "wind"
        assert w.json()["count"] == 1
        assert w.json()["geojson"]["features"][0]["properties"]["station_id"] == "VOHS"

        c = client.get("/api/weather/clouds")
        assert c.status_code == 200
        assert c.json()["layer_id"] == "clouds"
        assert c.json()["count"] == 1

        t = client.get("/api/weather/temperature")
        assert t.status_code == 200
        assert t.json()["layer_id"] == "temperature"
        assert t.json()["count"] == 2

    sample_precip = {
        "layer_id": "precipitation",
        "status": "ok",
        "source": "RainViewer (public radar)",
        "tile_url": "https://tilecache.rainviewer.com/v2/radar/123/256/{z}/{x}/{y}/2/1_1.png",
        "max_zoom": 7,
        "observation_time": "2026-12-28T17:00:00+00:00",
        "retrieved_at": "2026-12-28T17:01:00+00:00",
        "is_forecast": False,
        "cached": False,
    }
    with patch("app.api.routes.weather.fetch_precipitation_layer", new=AsyncMock(return_value=sample_precip)):
        p = client.get("/api/weather/precipitation")
        assert p.status_code == 200
        assert p.json()["layer_id"] == "precipitation"
        assert p.json()["status"] == "ok"
