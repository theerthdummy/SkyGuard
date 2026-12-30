"""Deterministic Phase 8 Route Weather Risk Analyzer.

Evaluates actual reported observations and advisory polygons against a route
corridor using explicit nautical-mile distances. Never fabricates geometry and
never claims a route is weather-safe solely because no advisory was found.
"""

import math
import uuid
from typing import Any

from app.aviation.geo import great_circle_distance_nm
from app.weather.models import (
    AirportWeatherSummary,
    FreshnessStatus,
    RouteWeatherFinding,
    WeatherAdvisory,
    WeatherHazardType,
    WeatherObservation,
    WeatherSeverity,
    WeatherThresholds,
)

SEVERITY_RANK = {
    WeatherSeverity.INFO: 0,
    WeatherSeverity.LOW: 1,
    WeatherSeverity.MODERATE: 2,
    WeatherSeverity.HIGH: 3,
    WeatherSeverity.CRITICAL: 4,
}


def _fid(prefix: str, key: str) -> str:
    return f"wx-{prefix}-{uuid.uuid5(uuid.NAMESPACE_DNS, key).hex[:8]}"


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    """Standard ray-casting point-in-polygon check."""
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _polygon_intersects_route(
    geometry: dict[str, Any] | None,
    route_coords: list[list[float]],
    corridor_width_nm: float,
) -> bool:
    if not geometry or geometry.get("type") != "Polygon" or not route_coords:
        return False
    rings = geometry.get("coordinates") or []
    if not rings or len(rings[0]) < 3:
        return False
    ring = rings[0]

    # Sample every route vertex (and midpoint on sparse legs)
    samples: list[list[float]] = []
    for i, pt in enumerate(route_coords):
        samples.append(pt)
        if i + 1 < len(route_coords):
            nxt = route_coords[i + 1]
            # Handle antimeridian cleanly
            dlon = nxt[0] - pt[0]
            if abs(dlon) <= 180.0:
                samples.append([(pt[0] + nxt[0]) / 2.0, (pt[1] + nxt[1]) / 2.0])

    for lon, lat in samples:
        if _point_in_ring(lon, lat, ring):
            return True
        for v_lon, v_lat in ring:
            if great_circle_distance_nm(lat, lon, v_lat, v_lon) <= corridor_width_nm:
                return True
    return False


def _map_advisory_hazard(hazard_raw: str | None) -> WeatherHazardType:
    h = (hazard_raw or "").upper()
    if "TS" in h or "CONV" in h or "THUNDER" in h:
        return WeatherHazardType.THUNDERSTORM_EXPOSURE
    if "ICE" in h or "ICING" in h:
        return WeatherHazardType.ICING_ADVISORY
    if "TURB" in h or "LLWS" in h:
        return WeatherHazardType.TURBULENCE_ADVISORY
    return WeatherHazardType.ADVERSE_WEATHER


def evaluate_observation_hazards(
    obs: WeatherObservation | None,
    label: str,
    thresholds: WeatherThresholds,
) -> list[RouteWeatherFinding]:
    findings: list[RouteWeatherFinding] = []
    if obs is None:
        findings.append(
            RouteWeatherFinding(
                finding_id=_fid("unavail", label),
                hazard_type=WeatherHazardType.WEATHER_DATA_UNAVAILABLE,
                severity=WeatherSeverity.MODERATE,
                affected_segment=label,
                source="aviationweather.gov",
                observation_timestamp=None,
                explanation=f"No METAR observation available for {label}. Missing data cannot be treated as safe weather.",
                data_freshness=FreshnessStatus.UNAVAILABLE,
            )
        )
        return findings

    fresh_status = obs.freshness.status if obs.freshness else FreshnessStatus.UNAVAILABLE
    if fresh_status == FreshnessStatus.STALE:
        findings.append(
            RouteWeatherFinding(
                finding_id=_fid("stale", f"{obs.station_id}:{obs.observation_time}"),
                hazard_type=WeatherHazardType.WEATHER_DATA_STALE,
                severity=WeatherSeverity.MODERATE,
                affected_segment=label,
                source=obs.source,
                observation_timestamp=obs.observation_time,
                explanation=f"METAR for {obs.station_id} is stale ({obs.freshness.reason if obs.freshness else 'age unknown'}).",
                data_freshness=fresh_status,
            )
        )

    if obs.weather_phenomena and "TS" in obs.weather_phenomena.upper():
        findings.append(
            RouteWeatherFinding(
                finding_id=_fid("ts", f"{obs.station_id}:{obs.observation_time}"),
                hazard_type=WeatherHazardType.THUNDERSTORM_EXPOSURE,
                severity=WeatherSeverity.HIGH,
                affected_segment=label,
                source=obs.source,
                observation_timestamp=obs.observation_time,
                explanation=f"Thunderstorm phenomena reported at {obs.station_id}: {obs.weather_phenomena}.",
                data_freshness=fresh_status,
            )
        )

    if obs.visibility is not None:
        if obs.visibility <= thresholds.low_visibility_sm_high:
            sev = WeatherSeverity.HIGH
        elif obs.visibility <= thresholds.low_visibility_sm_moderate:
            sev = WeatherSeverity.MODERATE
        else:
            sev = None
        if sev:
            findings.append(
                RouteWeatherFinding(
                    finding_id=_fid("vis", f"{obs.station_id}:{obs.observation_time}"),
                    hazard_type=WeatherHazardType.LOW_VISIBILITY,
                    severity=sev,
                    affected_segment=label,
                    source=obs.source,
                    observation_timestamp=obs.observation_time,
                    explanation=f"Low visibility reported at {obs.station_id}: {obs.visibility} SM.",
                    data_freshness=fresh_status,
                )
            )

    if obs.ceiling is not None:
        if obs.ceiling <= thresholds.low_ceiling_ft_high:
            sev = WeatherSeverity.HIGH
        elif obs.ceiling <= thresholds.low_ceiling_ft_moderate:
            sev = WeatherSeverity.MODERATE
        else:
            sev = None
        if sev:
            findings.append(
                RouteWeatherFinding(
                    finding_id=_fid("cig", f"{obs.station_id}:{obs.observation_time}"),
                    hazard_type=WeatherHazardType.LOW_CEILING,
                    severity=sev,
                    affected_segment=label,
                    source=obs.source,
                    observation_timestamp=obs.observation_time,
                    explanation=f"Low ceiling reported at {obs.station_id}: {int(obs.ceiling)} ft AGL.",
                    data_freshness=fresh_status,
                )
            )

    if obs.wind_speed_kt is not None:
        if obs.wind_speed_kt >= thresholds.strong_wind_kt_high:
            sev = WeatherSeverity.HIGH
        elif obs.wind_speed_kt >= thresholds.strong_wind_kt_moderate:
            sev = WeatherSeverity.MODERATE
        else:
            sev = None
        if sev:
            findings.append(
                RouteWeatherFinding(
                    finding_id=_fid("wnd", f"{obs.station_id}:{obs.observation_time}"),
                    hazard_type=WeatherHazardType.STRONG_WIND,
                    severity=sev,
                    affected_segment=label,
                    source=obs.source,
                    observation_timestamp=obs.observation_time,
                    explanation=f"Strong sustained wind at {obs.station_id}: {obs.wind_speed_kt} kt.",
                    data_freshness=fresh_status,
                )
            )

    if obs.wind_gust_kt is not None:
        if obs.wind_gust_kt >= thresholds.wind_gust_kt_high:
            sev = WeatherSeverity.HIGH
        elif obs.wind_gust_kt >= thresholds.wind_gust_kt_moderate:
            sev = WeatherSeverity.MODERATE
        else:
            sev = None
        if sev:
            findings.append(
                RouteWeatherFinding(
                    finding_id=_fid("gst", f"{obs.station_id}:{obs.observation_time}"),
                    hazard_type=WeatherHazardType.WIND_GUST,
                    severity=sev,
                    affected_segment=label,
                    source=obs.source,
                    observation_timestamp=obs.observation_time,
                    explanation=f"Significant wind gusts at {obs.station_id}: {obs.wind_gust_kt} kt.",
                    data_freshness=fresh_status,
                )
            )

    return findings


def analyze_route_weather(
    *,
    route_coords: list[list[float]],
    airport_weather: dict[str, AirportWeatherSummary],
    advisories: list[WeatherAdvisory],
    corridor_width_nm: float,
    thresholds: WeatherThresholds,
) -> tuple[list[RouteWeatherFinding], list[WeatherAdvisory], WeatherSeverity]:
    findings: list[RouteWeatherFinding] = []
    intersecting: list[WeatherAdvisory] = []

    for ident, summary in airport_weather.items():
        findings.extend(evaluate_observation_hazards(summary.metar, ident, thresholds))

    for adv in advisories:
        if _polygon_intersects_route(adv.geometry, route_coords, corridor_width_nm):
            intersecting.append(adv)
            haz = _map_advisory_hazard(adv.hazard_type)
            sev = (
                WeatherSeverity.HIGH
                if haz in (WeatherHazardType.THUNDERSTORM_EXPOSURE, WeatherHazardType.ICING_ADVISORY)
                else WeatherSeverity.MODERATE
            )
            valid_win = (
                f"{adv.valid_from.isoformat()} -> {adv.valid_to.isoformat()}"
                if adv.valid_from and adv.valid_to
                else None
            )
            findings.append(
                RouteWeatherFinding(
                    finding_id=_fid("adv", adv.advisory_id),
                    hazard_type=haz,
                    severity=sev,
                    affected_segment=f"ROUTE_CORRIDOR ({corridor_width_nm} NM)",
                    geographic_extent=adv.geometry,
                    valid_window=valid_win,
                    source=adv.source,
                    observation_timestamp=adv.valid_from,
                    explanation=(
                        f"{adv.advisory_type} ({adv.hazard_type or 'HAZARD'}) intersects route corridor. "
                        f"{(adv.description or '')[:160]}"
                    ).strip(),
                    data_freshness=FreshnessStatus.FRESH,
                    reference_id=adv.advisory_id,
                )
            )

    overall = (
        max((f.severity for f in findings), key=lambda s: SEVERITY_RANK[s])
        if findings
        else WeatherSeverity.INFO
    )
    return findings, intersecting, overall
