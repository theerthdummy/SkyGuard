"""Strict normalizers for AviationWeather.gov JSON responses.

Missing values are strictly preserved as None — never coerced to zero.
"""

from datetime import datetime, timezone
from typing import Any

from app.weather.freshness import (
    evaluate_forecast_freshness,
    evaluate_observation_freshness,
)
from app.weather.models import (
    CloudLayer,
    ForecastPeriod,
    WeatherAdvisory,
    WeatherForecast,
    WeatherObservation,
    WeatherThresholds,
)


def parse_dt(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _opt_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        cleaned = value.strip().rstrip("+")
        if not cleaned or cleaned.upper() in ("VRB", "M", "NA", "N/A"):
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_clouds(raw_clouds: Any) -> tuple[list[CloudLayer], float | None]:
    layers: list[CloudLayer] = []
    ceiling: float | None = None
    if not isinstance(raw_clouds, list):
        return layers, None
    for c in raw_clouds:
        if not isinstance(c, dict):
            continue
        cover = str(c.get("cover") or "").strip().upper()
        if not cover:
            continue
        base = _opt_float(c.get("base"))
        layers.append(CloudLayer(cover=cover, base_ft_agl=base))
        if cover in ("BKN", "OVC", "VV") and base is not None:
            if ceiling is None or base < ceiling:
                ceiling = base
    return layers, ceiling


def normalize_metar(
    item: dict[str, Any],
    *,
    retrieved_at: datetime | None = None,
    thresholds: WeatherThresholds | None = None,
) -> WeatherObservation | None:
    station = item.get("icaoId") or item.get("station_id")
    if not station:
        return None
    now = retrieved_at or datetime.now(tz=timezone.utc)
    obs_time = parse_dt(item.get("reportTime") or item.get("obsTime"))
    layers, ceiling = _parse_clouds(item.get("clouds"))
    raw_vis = item.get("visib")
    vis_str = str(raw_vis) if raw_vis is not None else None

    return WeatherObservation(
        station_id=str(station).strip().upper(),
        observation_time=obs_time,
        retrieved_at=now,
        latitude=_opt_float(item.get("lat")),
        longitude=_opt_float(item.get("lon")),
        wind_direction_deg=_opt_float(item.get("wdir")),
        wind_speed_kt=_opt_float(item.get("wspd")),
        wind_gust_kt=_opt_float(item.get("wgst")),
        visibility=_opt_float(raw_vis),
        visibility_raw=vis_str,
        temperature_c=_opt_float(item.get("temp")),
        dewpoint_c=_opt_float(item.get("dewp")),
        altimeter=_opt_float(item.get("altim")),
        weather_phenomena=item.get("wxString") or None,
        cloud_layers=layers,
        ceiling=ceiling,
        flight_category=item.get("fltCat") or None,
        raw_metar=item.get("rawOb") or item.get("raw_text") or None,
        source="aviationweather.gov",
        freshness=evaluate_observation_freshness(
            obs_time, now=now, thresholds=thresholds
        ),
    )


def normalize_taf(
    item: dict[str, Any],
    *,
    retrieved_at: datetime | None = None,
) -> WeatherForecast | None:
    station = item.get("icaoId") or item.get("station_id")
    if not station:
        return None
    now = retrieved_at or datetime.now(tz=timezone.utc)
    valid_from = parse_dt(item.get("validTimeFrom"))
    valid_to = parse_dt(item.get("validTimeTo"))
    periods: list[ForecastPeriod] = []
    for fc in item.get("fcsts") or []:
        if not isinstance(fc, dict):
            continue
        layers, _ = _parse_clouds(fc.get("clouds"))
        periods.append(
            ForecastPeriod(
                time_from=parse_dt(fc.get("timeFrom")),
                time_to=parse_dt(fc.get("timeTo")),
                change_indicator=fc.get("fcstChange") or None,
                wind_direction_deg=_opt_float(fc.get("wdir")),
                wind_speed_kt=_opt_float(fc.get("wspd")),
                wind_gust_kt=_opt_float(fc.get("wgst")),
                visibility=_opt_float(fc.get("visib")),
                weather_phenomena=fc.get("wxString") or None,
                cloud_layers=layers,
            )
        )
    return WeatherForecast(
        station_id=str(station).strip().upper(),
        issue_time=parse_dt(item.get("issueTime")),
        valid_from=valid_from,
        valid_to=valid_to,
        retrieved_at=now,
        forecast_periods=periods,
        raw_taf=item.get("rawTAF") or item.get("raw_text") or None,
        source="aviationweather.gov",
        freshness=evaluate_forecast_freshness(valid_from, valid_to, now=now),
    )


def _coords_to_polygon_geojson(raw_coords: Any) -> dict[str, Any] | None:
    """Convert AviationWeather coords array ([{lat, lon}, ...]) into GeoJSON Polygon."""
    if not isinstance(raw_coords, list) or len(raw_coords) < 3:
        return None
    ring: list[list[float]] = []
    for pt in raw_coords:
        if not isinstance(pt, dict):
            continue
        lat = _opt_float(pt.get("lat"))
        lon = _opt_float(pt.get("lon"))
        if lat is None or lon is None:
            continue
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            ring.append([lon, lat])
    if len(ring) < 3:
        return None
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def normalize_advisory(
    item: dict[str, Any],
    *,
    advisory_type: str = "ISIGMET",
    retrieved_at: datetime | None = None,
) -> WeatherAdvisory | None:
    raw_id = (
        item.get("isigmetId")
        or item.get("airSigmetId")
        or item.get("seriesId")
        or item.get("id")
    )
    if raw_id is None:
        raw_text = item.get("rawSigmet") or item.get("rawAirSigmet") or ""
        if not raw_text:
            return None
        adv_id = f"{advisory_type.lower()}-{abs(hash(raw_text)) % 10**10}"
    else:
        adv_id = f"{advisory_type.lower()}-{raw_id}"

    now = retrieved_at or datetime.now(tz=timezone.utc)
    geom = _coords_to_polygon_geojson(item.get("coords"))
    return WeatherAdvisory(
        advisory_id=adv_id,
        advisory_type=advisory_type,
        hazard_type=item.get("hazard") or None,
        issuing_authority=item.get("firId") or item.get("firName") or item.get("icaoId") or None,
        valid_from=parse_dt(item.get("validTimeFrom")),
        valid_to=parse_dt(item.get("validTimeTo")),
        retrieved_at=now,
        geometry=geom,
        altitude_min=_opt_float(item.get("base") or item.get("altitudeLow1")),
        altitude_max=_opt_float(item.get("top") or item.get("altitudeHi1")),
        description=item.get("rawSigmet") or item.get("rawAirSigmet") or item.get("raw") or None,
        source="aviationweather.gov",
    )
