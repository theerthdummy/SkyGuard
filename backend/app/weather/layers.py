"""Phase 10F Advanced Weather Visualization layer providers.

Integrates real RainViewer public precipitation radar tiles and real
AviationWeather.gov station METAR observations for wind, clouds, and
temperature. Never fabricates imagery or interpolates unsupported regions.
"""

from datetime import datetime, timezone
from typing import Any

import httpx

from app.aviation.cache import TTLCache
from app.weather.service import WeatherIntelligenceService

RAINVIEWER_MAPS_URL = "https://api.rainviewer.com/public/weather-maps.json"

# Representative real global ICAO stations for non-interpolated point observations
DEFAULT_STATION_IDS = [
    "VOHS", "VIDP", "VOBL", "VOMM", "VABB", "VECC",
    "OMDB", "WSSS", "RJTT", "ZBAA",
    "EGLL", "LFPG", "EDDF",
    "KJFK", "KLAX", "KORD",
    "YSSY", "FAOR", "SBGR",
]

_rv_cache = TTLCache(default_ttl=120)
_station_cache = TTLCache(default_ttl=120)


async def fetch_precipitation_layer(
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Fetch latest real RainViewer radar frame metadata and XYZ tile URL."""
    cached = _rv_cache.get("rainviewer_latest")
    if cached is not None:
        return {**cached, "cached": True}

    now_iso = datetime.now(tz=timezone.utc).isoformat()
    try:
        async with httpx.AsyncClient(timeout=8.0, transport=transport) as client:
            resp = await client.get(
                RAINVIEWER_MAPS_URL,
                headers={"User-Agent": "SkyGuard-Prototype/0.1 (educational)"},
            )
            if resp.status_code == 429:
                return {
                    "layer_id": "precipitation",
                    "status": "rate_limited",
                    "tile_url": None,
                    "source": "RainViewer",
                    "retrieved_at": now_iso,
                    "message": "RainViewer rate limit reached.",
                }
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        return {
            "layer_id": "precipitation",
            "status": "unavailable",
            "tile_url": None,
            "source": "RainViewer",
            "retrieved_at": now_iso,
            "message": f"RainViewer unavailable ({type(exc).__name__}).",
        }

    host = str(data.get("host") or "").rstrip("/")
    past = (data.get("radar") or {}).get("past") or []
    if not host or not past:
        return {
            "layer_id": "precipitation",
            "status": "unavailable",
            "tile_url": None,
            "source": "RainViewer",
            "retrieved_at": now_iso,
            "message": "No radar frames returned by RainViewer.",
        }

    latest = past[-1]
    path = latest.get("path")
    frame_ts = latest.get("time")
    obs_iso = (
        datetime.fromtimestamp(float(frame_ts), tz=timezone.utc).isoformat()
        if frame_ts is not None
        else None
    )
    tile_url = f"{host}{path}/256/{{z}}/{{x}}/{{y}}/2/1_1.png"
    result = {
        "layer_id": "precipitation",
        "status": "ok",
        "source": "RainViewer (public radar)",
        "tile_url": tile_url,
        "max_zoom": 7,
        "observation_time": obs_iso,
        "retrieved_at": now_iso,
        "is_forecast": False,
        "attribution": "RainViewer",
        "units": "dBZ reflectivity (color scale)",
        "cached": False,
    }
    _rv_cache.set("rainviewer_latest", result)
    return result


async def fetch_station_observations_geojson(
    weather_service: WeatherIntelligenceService,
    station_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Fetch real METAR observations for wind, clouds, and temperature layers."""
    ids = [s.upper() for s in (station_ids or DEFAULT_STATION_IDS)]
    cache_key = "wx_stations:" + ",".join(sorted(ids))
    cached = _station_cache.get(cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    obs_list, err = await weather_service.provider.fetch_metar(ids)
    now_iso = datetime.now(tz=timezone.utc).isoformat()
    if err is not None:
        return {
            "status": err,
            "source": "aviationweather.gov",
            "retrieved_at": now_iso,
            "count": 0,
            "features": [],
            "cached": False,
        }

    features: list[dict[str, Any]] = []
    for obs in obs_list:
        if obs.latitude is None or obs.longitude is None:
            continue
        top_cover = obs.cloud_layers[-1].cover if obs.cloud_layers else None
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [obs.longitude, obs.latitude],
                },
                "properties": {
                    "station_id": obs.station_id,
                    "observation_time": obs.observation_time.isoformat() if obs.observation_time else None,
                    "wind_direction_deg": obs.wind_direction_deg,
                    "wind_speed_kt": obs.wind_speed_kt,
                    "wind_gust_kt": obs.wind_gust_kt,
                    "temperature_c": obs.temperature_c,
                    "cloud_cover": top_cover,
                    "ceiling_ft": obs.ceiling,
                    "visibility": obs.visibility,
                    "freshness": obs.freshness.status.value if obs.freshness else "UNAVAILABLE",
                    "source": obs.source,
                },
            }
        )

    payload = {
        "status": "ok" if features else "unavailable",
        "source": "aviationweather.gov",
        "retrieved_at": now_iso,
        "count": len(features),
        "features": features,
        "cached": False,
    }
    _station_cache.set(cache_key, payload)
    return payload


def get_layer_catalogue() -> list[dict[str, Any]]:
    return [
        {
            "layer_id": "precipitation",
            "name": "Precipitation Radar",
            "source": "RainViewer (public radar)",
            "kind": "raster_tiles",
            "units": "dBZ reflectivity",
            "default_enabled": False,
            "status": "available",
            "note": "Observed global precipitation radar tiles (free tier max zoom 7). Not forecast.",
        },
        {
            "layer_id": "advisories",
            "name": "Aviation Advisories (SIGMET/AIRMET)",
            "source": "AviationWeather.gov",
            "kind": "geojson_polygons",
            "units": "Hazard polygons",
            "default_enabled": False,
            "status": "available",
            "note": "Reuses Phase 8 SIGMET/AIRMET polygons. Not radar imagery.",
        },
        {
            "layer_id": "wind",
            "name": "Station Wind",
            "source": "AviationWeather.gov METAR",
            "kind": "geojson_points",
            "units": "deg / kt",
            "default_enabled": False,
            "status": "available",
            "note": "Point observations only — not interpolated across unsupported regions.",
        },
        {
            "layer_id": "clouds",
            "name": "Station Cloud Cover",
            "source": "AviationWeather.gov METAR",
            "kind": "geojson_points",
            "units": "CLR/FEW/SCT/BKN/OVC",
            "default_enabled": False,
            "status": "available",
            "note": "Reported station cloud cover & ceiling (ft AGL) — not decorative satellite imagery.",
        },
        {
            "layer_id": "temperature",
            "name": "Station Temperature",
            "source": "AviationWeather.gov METAR",
            "kind": "geojson_points",
            "units": "°C",
            "default_enabled": False,
            "status": "available",
            "note": "Reported station temperature (°C) — no synthetic contour gradients.",
        },
    ]
