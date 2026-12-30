"""Mocked unit tests for SkyGuard aviation providers and API routes."""

import asyncio
import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.aviation.airport_repository import AirportRepository
from app.aviation.opensky_client import OpenSkyClient
from app.aviation.weather_client import AviationWeatherClient
from app.main import app

client = TestClient(app)


def test_aviation_status_endpoint() -> None:
    response = client.get("/api/aviation/status")
    assert response.status_code == 200
    body = response.json()
    names = {p["name"] for p in body["providers"]}
    assert {"opensky", "aviationweather", "ourairports"}.issubset(names)
    assert "educational" in body["disclaimer"].lower()


def test_opensky_unconfigured_returns_safe_response() -> None:
    os_client = OpenSkyClient(client_id="", client_secret="")
    res = asyncio.run(os_client.get_traffic(lamin=10, lomin=70, lamax=25, lomax=88))
    assert res.status == "unconfigured"
    assert res.aircraft == []
    assert res.count == 0
    assert res.source == "opensky"


def test_opensky_oauth_normalization_and_caching() -> None:
    calls: dict[str, int] = {"token": 0, "states": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "openid-connect/token" in str(request.url):
            calls["token"] += 1
            return httpx.Response(
                200,
                json={"access_token": "tok-123", "expires_in": 300},
            )
        if "/states/all" in str(request.url):
            calls["states"] += 1
            assert request.headers.get("Authorization") == "Bearer tok-123"
            return httpx.Response(
                200,
                json={
                    "time": 1735130000,
                    "states": [
                        [
                            "800123",
                            "AIC101  ",
                            "India",
                            1735129998,
                            1735129999,
                            78.48,
                            17.38,
                            10000.0,
                            False,
                            230.0,
                            180.5,
                            -2.5,
                            None,
                            10120.0,
                        ]
                    ],
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    os_client = OpenSkyClient(
        client_id="demo-id",
        client_secret="demo-secret",
        cache_ttl_seconds=60,
        transport=transport,
    )

    first = asyncio.run(os_client.get_traffic(lamin=10, lomin=70, lamax=25, lomax=88))
    assert first.status == "ok"
    assert first.count == 1
    ac = first.aircraft[0]
    assert ac.icao24 == "800123"
    assert ac.callsign == "AIC101"
    assert ac.source == "opensky"
    assert ac.latitude == 17.38
    assert ac.longitude == 78.48
    assert ac.altitude == 10120.0
    assert ac.ground_speed is not None
    assert ac.on_ground is False

    # Second call should be served from cache
    second = asyncio.run(os_client.get_traffic(lamin=10, lomin=70, lamax=25, lomax=88))
    assert second.cached is True
    assert second.status == "cached"
    assert calls["states"] == 1
    assert calls["token"] == 1


def test_opensky_rate_limit_and_token_refresh() -> None:
    attempts = {"states": 0, "tokens": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "openid-connect/token" in str(request.url):
            attempts["tokens"] += 1
            return httpx.Response(
                200,
                json={"access_token": f"tok-{attempts['tokens']}", "expires_in": 300},
            )
        if "/states/all" in str(request.url):
            attempts["states"] += 1
            if attempts["states"] == 1:
                return httpx.Response(401, json={"error": "expired"})
            return httpx.Response(429, json={"error": "rate_limited"})
        return httpx.Response(404)

    os_client = OpenSkyClient(
        client_id="id",
        client_secret="secret",
        transport=httpx.MockTransport(handler),
    )
    res = asyncio.run(os_client.get_traffic())
    assert attempts["tokens"] == 2
    assert res.status == "rate_limited"
    assert res.count == 0


def test_weather_client_metar_taf_sigmet_and_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/metar"):
            return httpx.Response(
                200,
                json=[
                    {
                        "icaoId": "VOHS",
                        "reportTime": "2026-12-25T14:30:00Z",
                        "rawOb": "VOHS 251430Z 27006KT 6000 FEW025 26/15 Q1015",
                        "temp": 26,
                        "wspd": 6,
                        "wdir": 270,
                        "visib": "6+",
                    }
                ],
            )
        if path.endswith("/taf"):
            return httpx.Response(
                200,
                json=[
                    {
                        "icaoId": "VOHS",
                        "issueTime": "2026-12-25T11:00:00Z",
                        "validTimeFrom": 1798196400,
                        "validTimeTo": 1798282800,
                        "rawTAF": "TAF VOHS 251100Z 2512/2618 27008KT 6000 SCT025",
                    }
                ],
            )
        if path.endswith("/isigmet"):
            return httpx.Response(500, content=b"server error")
        return httpx.Response(404)

    wc = AviationWeatherClient(transport=httpx.MockTransport(handler))
    metar = asyncio.run(wc.get_metar(ids="VOHS"))
    assert metar.status == "ok"
    assert metar.observations[0].station_id == "VOHS"
    assert metar.observations[0].temperature == 26
    assert metar.observations[0].source == "aviationweather.gov"

    taf = asyncio.run(wc.get_taf(ids="VOHS"))
    assert taf.status == "ok"
    assert taf.forecasts[0].station_id == "VOHS"

    sigmets = asyncio.run(wc.get_sigmets())
    assert sigmets.status == "error"
    assert sigmets.sigmets == []


def test_airport_repository_load_and_nearby(tmp_path: Path) -> None:
    airports_csv = tmp_path / "airports.csv"
    airports_csv.write_text(
        "ident,iata_code,name,latitude_deg,longitude_deg,elevation_ft,municipality,iso_country\n"
        "VOHS,HYD,Rajiv Gandhi International Airport,17.2403,78.4294,2024,Hyderabad,IN\n"
        "VOBL,BLR,Kempegowda International Airport,13.1986,77.7066,3000,Bengaluru,IN\n"
        "VOMM,MAA,Chennai International Airport,12.9941,80.1709,52,Chennai,IN\n",
        encoding="utf-8",
    )
    runways_csv = tmp_path / "runways.csv"
    runways_csv.write_text(
        "id,airport_ident,length_ft,width_ft,surface,lighted,closed,le_ident,he_ident\n"
        "101,VOHS,13976,197,ASP,1,0,09R,27L\n",
        encoding="utf-8",
    )

    repo = AirportRepository(data_dir=tmp_path)
    assert repo.is_loaded is True

    hyd = repo.get_by_identifier("HYD")
    assert hyd is not None
    assert hyd.icao == "VOHS"
    assert hyd.reference_only is True
    assert len(hyd.runways) == 1
    assert hyd.runways[0].length_ft == 13976

    nearby = repo.find_nearby("VOHS", radius_nm=400)
    assert nearby.count == 2
    assert nearby.airports[0].icao == "VOBL"
    assert nearby.airports[0].distance_nm is not None


def test_traffic_route_rejects_partial_bbox() -> None:
    res = client.get("/api/aviation/traffic?lamin=10&lomin=70")
    assert res.status_code == 400
    assert json.loads(res.text)["detail"]
