"""Phase 8 tests for Weather Intelligence, normalization, route analysis & APIs."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.safety.engine import SafetyEngine
from app.weather.freshness import (
    evaluate_forecast_freshness,
    evaluate_observation_freshness,
)
from app.weather.models import (
    FreshnessStatus,
    WeatherAdvisory,
    WeatherHazardType,
    WeatherSeverity,
    WeatherThresholds,
)
from app.weather.normalizer import (
    normalize_advisory,
    normalize_metar,
    normalize_taf,
)
from app.weather.providers.aviation_weather import AviationWeatherProvider
from app.weather.repository import WeatherRepository
from app.weather.route_analyzer import analyze_route_weather, evaluate_observation_hazards
from app.weather.service import WeatherIntelligenceService


def test_metar_taf_advisory_normalization_preserves_none():
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
    obs = normalize_metar(
        {
            "icaoId": "vohs",
            "reportTime": "2026-12-28T11:30:00Z",
            "wdir": "VRB",
            "wspd": 28,
            "wgst": 38,
            "visib": "2.5",
            "clouds": [{"cover": "SCT", "base": 2500}, {"cover": "OVC", "base": 800}],
            "wxString": "TSRA",
            "rawOb": "VOHS 281130Z VRB28G38KT 2.5SM TSRA OVC008",
        },
        retrieved_at=now,
    )
    assert obs is not None
    assert obs.station_id == "VOHS"
    assert obs.wind_direction_deg is None  # VRB preserved as None
    assert obs.temperature_c is None  # missing field stays None, never 0
    assert obs.wind_speed_kt == 28.0
    assert obs.wind_gust_kt == 38.0
    assert obs.ceiling == 800.0
    assert obs.freshness.status == FreshnessStatus.FRESH

    taf = normalize_taf(
        {
            "icaoId": "VIDP",
            "validTimeFrom": int((now - timedelta(hours=1)).timestamp()),
            "validTimeTo": int((now + timedelta(hours=12)).timestamp()),
            "rawTAF": "TAF VIDP 281100Z ...",
            "fcsts": [{"wspd": 15, "visib": "6+"}],
        },
        retrieved_at=now,
    )
    assert taf is not None
    assert taf.station_id == "VIDP"
    assert len(taf.forecast_periods) == 1
    assert taf.forecast_periods[0].visibility == 6.0
    assert taf.freshness.status == FreshnessStatus.FRESH

    adv = normalize_advisory(
        {
            "isigmetId": 42,
            "hazard": "TS",
            "firId": "VOMF",
            "coords": [
                {"lat": 16.0, "lon": 77.0},
                {"lat": 16.0, "lon": 80.0},
                {"lat": 19.0, "lon": 80.0},
                {"lat": 19.0, "lon": 77.0},
            ],
            "rawSigmet": "VOMF SIGMET TS",
        },
        advisory_type="ISIGMET",
        retrieved_at=now,
    )
    assert adv is not None
    assert adv.geometry["type"] == "Polygon"
    assert adv.geometry["coordinates"][0][0] == adv.geometry["coordinates"][0][-1]


def test_freshness_stale_and_unavailable():
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
    assert evaluate_observation_freshness(None, now=now).status == FreshnessStatus.UNAVAILABLE
    assert (
        evaluate_observation_freshness(now - timedelta(hours=3), now=now).status
        == FreshnessStatus.STALE
    )
    assert (
        evaluate_forecast_freshness(
            now - timedelta(hours=10), now - timedelta(hours=1), now=now
        ).status
        == FreshnessStatus.STALE
    )


def test_route_analyzer_hazards_antimeridian_and_safety_engine():
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
    th = WeatherThresholds(corridor_width_nm=50.0)
    obs = normalize_metar(
        {
            "icaoId": "VOHS",
            "reportTime": now.isoformat(),
            "wspd": 36,
            "wgst": 42,
            "visib": 0.8,
            "clouds": [{"cover": "BKN", "base": 400}],
            "wxString": "+TSRA",
        },
        retrieved_at=now,
        thresholds=th,
    )
    hazards = {f.hazard_type for f in evaluate_observation_hazards(obs, "VOHS", th)}
    assert WeatherHazardType.THUNDERSTORM_EXPOSURE in hazards
    assert WeatherHazardType.LOW_VISIBILITY in hazards
    assert WeatherHazardType.LOW_CEILING in hazards
    assert WeatherHazardType.STRONG_WIND in hazards
    assert WeatherHazardType.WIND_GUST in hazards

    # Polygon intersecting route
    adv = WeatherAdvisory(
        advisory_id="isigmet-99",
        advisory_type="ISIGMET",
        hazard_type="CONVECTIVE",
        valid_from=now,
        valid_to=now + timedelta(hours=2),
        geometry={
            "type": "Polygon",
            "coordinates": [[[77.0, 18.0], [80.0, 18.0], [80.0, 21.0], [77.0, 21.0], [77.0, 18.0]]],
        },
        description="Convective SIGMET",
    )
    findings, inter, overall = analyze_route_weather(
        route_coords=[[78.4, 17.2], [78.4, 22.0]],
        airport_weather={},
        advisories=[adv],
        corridor_width_nm=50.0,
        thresholds=th,
    )
    assert len(inter) == 1
    assert overall == WeatherSeverity.HIGH

    # Antimeridian route does not crash or falsely match distant advisory
    _, inter_am, _ = analyze_route_weather(
        route_coords=[[179.0, 10.0], [-179.0, 10.0]],
        airport_weather={},
        advisories=[adv],
        corridor_width_nm=50.0,
        thresholds=th,
    )
    assert inter_am == []

    # Safety Engine deduplicates recorded weather findings
    se = SafetyEngine()
    se.record_weather_findings("AI404", "sim-ai404-emergency", findings)
    se.record_weather_findings("AI404", "sim-ai404-emergency", findings)
    assert len(se.list_events(aircraft_id="AI404")) == len(findings)


def test_provider_timeout_rate_limit_and_historical_separation(tmp_path):
    async def _run():
        def timeout_handler(_req):
            raise httpx.ReadTimeout("timeout")

        p_to = AviationWeatherProvider(
            max_retries=0, transport=httpx.MockTransport(timeout_handler)
        )
        obs, err = await p_to.fetch_metar(["VOHS"])
        assert obs == [] and err == "timeout"

        def rl_handler(_req):
            return httpx.Response(429, text="Too many requests")

        p_rl = AviationWeatherProvider(
            max_retries=0, transport=httpx.MockTransport(rl_handler)
        )
        obs2, err2 = await p_rl.fetch_metar(["VOHS"])
        assert obs2 == [] and err2 == "rate_limited"

        repo = WeatherRepository(db_path=tmp_path / "wx.db")
        t_obs = datetime(2026, 12, 28, 10, 0, 0, tzinfo=timezone.utc)
        norm = normalize_metar(
            {"icaoId": "VOHS", "reportTime": t_obs.isoformat(), "temp": 26},
            retrieved_at=t_obs,
        )
        assert repo.save_observations([norm]) == 1
        assert repo.save_observations([norm]) == 0  # dedup
        # Query before observation -> None (never leaks future/current weather!)
        assert repo.get_historical_observation("VOHS", t_obs - timedelta(hours=1)) is None
        hist = repo.get_historical_observation("VOHS", t_obs + timedelta(minutes=30))
        assert hist is not None and hist.is_historical is True

    asyncio.run(_run())


def test_weather_api_endpoints():
    client = TestClient(app)
    r_status = client.get("/api/weather/status")
    assert r_status.status_code == 200
    assert r_status.json()["provider"] == "aviationweather.gov"

    r_hist = client.get(
        "/api/weather/historical/ZZZZ",
        params={"at": "2020-01-01T00:00:00Z"},
    )
    assert r_hist.status_code == 404
