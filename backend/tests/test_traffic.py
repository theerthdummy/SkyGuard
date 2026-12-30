"""Unit tests for Phase 2 OpenSky live aviation traffic integration."""

import asyncio
from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient

from app.api.routes.traffic import LiveTrafficService
from app.main import app

client = TestClient(app)


def test_traffic_status_and_unconfigured() -> None:
    st = client.get("/api/traffic/status")
    assert st.status_code == 200
    assert st.json()["provider"] == "opensky"

    svc = LiveTrafficService(client_id="", client_secret="")
    res = asyncio.run(svc.fetch())
    assert res.status == "unconfigured"
    assert res.items == []


def test_traffic_unit_conversions_dedup_and_staleness() -> None:
    now_ts = int(datetime.now(tz=timezone.utc).timestamp())
    stale_ts = now_ts - 300

    def handler(request: httpx.Request) -> httpx.Response:
        if "openid-connect/token" in str(request.url):
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 300})
        return httpx.Response(
            200,
            json={
                "states": [
                    # Older duplicate
                    [
                        "800aaa", "AIC101", "India", stale_ts, stale_ts,
                        78.4, 17.3, 10000.0, False, 200.0, 90.0, 5.0, None, 10100.0, "1234", False, 0
                    ],
                    # Newer duplicate (should win)
                    [
                        "800aaa", "AIC101", "India", now_ts, now_ts,
                        78.5, 17.4, 10000.0, False, 230.0, 180.0, 0.0, None, 10200.0, "1234", False, 0
                    ],
                    # Stale aircraft
                    [
                        "800bbb", None, "India", stale_ts, stale_ts,
                        77.0, 13.0, None, True, 0.0, None, None, None, None, None, False, 0
                    ],
                ]
            },
        )

    svc = LiveTrafficService(
        client_id="id",
        client_secret="secret",
        transport=httpx.MockTransport(handler),
    )
    res = asyncio.run(svc.fetch(lamin=10, lomin=70, lamax=25, lomax=85))
    assert res.status == "ok"
    assert res.count == 2  # deduplicated

    a1 = svc.get_aircraft("800aaa")
    assert a1 is not None
    assert a1.source == "REAL"
    assert a1.latitude == 17.4
    assert a1.baro_altitude_ft is not None and 32000 < a1.baro_altitude_ft < 33000
    assert a1.velocity_kts is not None and 440 < a1.velocity_kts < 455
    assert a1.stale is False

    a2 = svc.get_aircraft("800bbb")
    assert a2 is not None
    assert a2.callsign is None
    assert a2.baro_altitude_ft is None
    assert a2.on_ground is True
    assert a2.stale is True
