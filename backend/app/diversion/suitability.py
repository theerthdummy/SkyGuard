"""Deterministic airport suitability evaluation using fuel, runway & weather data."""

from datetime import datetime, timezone

from app.aviation.fuel_engine import compute_fuel_consumed
from app.diversion.models import (
    AircraftStateSnapshot,
    CandidateEvaluation,
    CandidateFuelInfo,
    CandidateWeatherInfo,
    SuitabilityClassification,
)
from app.weather.service import WeatherIntelligenceService


def _evaluate_fuel(
    candidate: CandidateEvaluation,
    snapshot: AircraftStateSnapshot,
    reserve_minutes: float,
) -> tuple[CandidateFuelInfo, float | None, list[str]]:
    missing: list[str] = []
    if snapshot.fuel_remaining_kg is None:
        missing.append("fuel_remaining_kg")
    if snapshot.fuel_flow_kg_per_hour is None or snapshot.fuel_flow_kg_per_hour <= 0:
        missing.append("fuel_flow_kg_per_hour")
    if snapshot.groundspeed_kts is None or snapshot.groundspeed_kts <= 0:
        missing.append("groundspeed_kts")

    if missing:
        return (
            CandidateFuelInfo(
                status="INSUFFICIENT_DATA",
                estimated_distance_nm=candidate.distance_nm,
            ),
            None,
            missing,
        )

    duration_s = (candidate.distance_nm / snapshot.groundspeed_kts) * 3600.0
    required = compute_fuel_consumed(snapshot.fuel_flow_kg_per_hour, duration_s) or 0.0
    reserve_kg = round(snapshot.fuel_flow_kg_per_hour * (reserve_minutes / 60.0), 1)
    on_arrival = round(snapshot.fuel_remaining_kg - required, 1)

    if on_arrival < 0:
        status = "INSUFFICIENT_FUEL"
        score = 0.0
    elif on_arrival < reserve_kg:
        status = "MARGINAL"
        score = 0.55
    else:
        status = "FEASIBLE"
        score = 1.0

    return (
        CandidateFuelInfo(
            status=status,
            estimated_distance_nm=candidate.distance_nm,
            estimated_fuel_required_kg=round(required, 1),
            estimated_fuel_on_arrival_kg=on_arrival,
            reserve_fuel_kg=reserve_kg,
        ),
        score,
        [],
    )


def _evaluate_weather(
    candidate: CandidateEvaluation,
    weather_service: WeatherIntelligenceService | None,
) -> tuple[CandidateWeatherInfo, float | None, list[str]]:
    if weather_service is None:
        return CandidateWeatherInfo(status="UNAVAILABLE"), None, ["weather_data"]

    station = (candidate.icao_code or candidate.ident).upper()
    obs = weather_service.get_historical_weather(station, datetime.now(tz=timezone.utc))
    if obs is None:
        return (
            CandidateWeatherInfo(
                status="UNAVAILABLE",
                station_id=station,
                freshness="UNAVAILABLE",
            ),
            None,
            ["weather_observation"],
        )

    fresh = obs.freshness.status.value if obs.freshness else "UNAVAILABLE"
    score = 0.85
    if obs.weather_phenomena and "TS" in obs.weather_phenomena.upper():
        score = 0.2
    elif obs.visibility is not None and obs.visibility < 1.0:
        score = 0.3
    elif obs.visibility is not None and obs.visibility < 3.0:
        score = 0.6
    elif obs.ceiling is not None and obs.ceiling < 500:
        score = 0.3
    if fresh == "STALE":
        score = round(score * 0.75, 2)

    return (
        CandidateWeatherInfo(
            status="AVAILABLE",
            station_id=obs.station_id,
            freshness=fresh,
            observation_time=obs.observation_time,
            wind_speed_kt=obs.wind_speed_kt,
            wind_gust_kt=obs.wind_gust_kt,
            visibility=obs.visibility,
            ceiling_ft=obs.ceiling,
            weather_phenomena=obs.weather_phenomena,
            raw_metar=obs.raw_metar,
            source=obs.source,
        ),
        score,
        [] if fresh == "FRESH" else [f"weather_{fresh.lower()}"],
    )


def evaluate_candidate(
    candidate: CandidateEvaluation,
    snapshot: AircraftStateSnapshot,
    *,
    reserve_minutes: float = 45.0,
    weather_service: WeatherIntelligenceService | None = None,
) -> CandidateEvaluation:
    reasons: list[str] = []
    missing: list[str] = ["operational_availability (NOTAMs/ATC not integrated)"]

    fuel_info, fuel_score, fuel_missing = _evaluate_fuel(
        candidate, snapshot, reserve_minutes
    )
    missing.extend(fuel_missing)
    if fuel_info.status == "FEASIBLE":
        reasons.append(
            f"Fuel feasible: est. {fuel_info.estimated_fuel_on_arrival_kg} kg on arrival (reserve {fuel_info.reserve_fuel_kg} kg)."
        )
    elif fuel_info.status == "MARGINAL":
        reasons.append(
            f"Fuel marginal: est. {fuel_info.estimated_fuel_on_arrival_kg} kg on arrival (below {fuel_info.reserve_fuel_kg} kg reserve)."
        )
    elif fuel_info.status == "INSUFFICIENT_FUEL":
        reasons.append(
            f"Insufficient fuel: est. deficit of {abs(fuel_info.estimated_fuel_on_arrival_kg or 0)} kg."
        )
    else:
        reasons.append("Insufficient fuel/performance inputs to verify reachability.")

    wx_info, wx_score, wx_missing = _evaluate_weather(candidate, weather_service)
    missing.extend(wx_missing)
    if wx_info.status == "AVAILABLE":
        reasons.append(
            f"METAR ({wx_info.freshness}) available for {wx_info.station_id}."
        )
    else:
        reasons.append("Weather observation unavailable for candidate.")

    # Runway reference evaluation (never assumes longest runway = certified suitability)
    open_runways = [r for r in candidate.runway_summary if r.closed is not True]
    rwy_score: float | None = None
    if not candidate.has_runway_data:
        missing.append("runway_reference_data")
        reasons.append("No published runway reference records available.")
    elif not open_runways:
        rwy_score = 0.0
        reasons.append("All recorded runways in reference data are marked closed.")
    else:
        max_len = max((r.length_ft or 0) for r in open_runways)
        if max_len >= 6000:
            rwy_score = 0.9
        elif max_len > 0:
            rwy_score = 0.65
        else:
            rwy_score = 0.4
            missing.append("runway_length_ft")
        reasons.append(
            f"{len(open_runways)} open reference runway(s) recorded (live status UNKNOWN)."
        )

    dist_score = round(max(0.0, min(1.0, 1.0 - (candidate.distance_nm / 400.0))), 3)
    completeness_fields = [
        fuel_score is not None,
        wx_score is not None,
        rwy_score is not None,
    ]
    completeness_score = round(sum(completeness_fields) / len(completeness_fields), 3)

    # Suitability classification with explicit hard constraints
    if fuel_info.status == "INSUFFICIENT_FUEL" or (candidate.has_runway_data and not open_runways):
        suitability = SuitabilityClassification.UNSUITABLE
    elif fuel_info.status == "INSUFFICIENT_DATA" or not candidate.has_runway_data:
        suitability = SuitabilityClassification.INSUFFICIENT_DATA
    elif (
        fuel_info.status == "FEASIBLE"
        and wx_score is not None
        and wx_score >= 0.6
        and rwy_score is not None
        and rwy_score >= 0.65
    ):
        suitability = SuitabilityClassification.SUITABLE_WITH_AVAILABLE_DATA
    else:
        suitability = SuitabilityClassification.CONDITIONALLY_SUITABLE

    advantages: list[str] = []
    risks: list[str] = []
    if fuel_info.status == "FEASIBLE":
        advantages.append(f"Fuel margin feasible ({fuel_info.estimated_fuel_on_arrival_kg} kg est. on arrival)")
    elif fuel_info.status == "MARGINAL":
        risks.append("Estimated arrival fuel below configured reserve threshold")
    elif fuel_info.status == "INSUFFICIENT_FUEL":
        risks.append("Estimated fuel insufficient to reach this airport")
    else:
        risks.append("Fuel reachability cannot be verified (missing telemetry)")

    if wx_info.status == "AVAILABLE" and wx_score is not None and wx_score >= 0.7:
        advantages.append(f"Reported METAR ({wx_info.freshness}) favorable for available fields")
    elif wx_info.status == "AVAILABLE":
        risks.append(f"Weather caution or stale observation ({wx_info.freshness})")
    else:
        risks.append("No METAR observation available")

    if candidate.has_runway_data and open_runways:
        advantages.append(f"{len(open_runways)} open reference runway(s) recorded")
    else:
        risks.append("Missing or closed runway reference data")

    if candidate.position_relative == "AHEAD":
        advantages.append("Located ahead of current aircraft heading")
    elif candidate.position_relative == "BEHIND":
        risks.append("Requires turn-back behind current heading")

    if suitability == SuitabilityClassification.SUITABLE_WITH_AVAILABLE_DATA:
        res_suit = "HIGH"
    elif suitability == SuitabilityClassification.CONDITIONALLY_SUITABLE:
        res_suit = "MODERATE"
    elif suitability == SuitabilityClassification.UNSUITABLE:
        res_suit = "LOW"
    else:
        res_suit = "INSUFFICIENT_DATA"

    return candidate.model_copy(
        update={
            "fuel": fuel_info,
            "weather": wx_info,
            "suitability": suitability,
            "estimated_resolution_suitability": res_suit,
            "advantages": advantages,
            "risks": risks,
            "dimension_scores": {
                "fuel_feasibility": fuel_score,
                "weather": wx_score,
                "runway": rwy_score,
                "distance": dist_score,
                "data_completeness": completeness_score,
            },
            "reasons": reasons,
            "missing_information": sorted(set(missing)),
        }
    )
