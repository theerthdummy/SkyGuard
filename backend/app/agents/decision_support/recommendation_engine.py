"""Deterministic recommendation engine evaluating validated DecisionContext."""

import uuid
from datetime import datetime, timezone

from app.agents.decision_support.explanation_engine import build_explanation
from app.agents.decision_support.models import (
    DecisionContext,
    Recommendation,
    RecommendationCategory,
    RecommendationSeverity,
    RecommendationStatus,
)


def _rec_id() -> str:
    return f"rec-{uuid.uuid4().hex[:10]}"


def generate_deterministic_recommendations(
    ctx: DecisionContext,
    provider_used: str = "deterministic_local",
) -> list[Recommendation]:
    """Generate contextual, non-fabricated recommendations from DecisionContext."""
    recs: list[Recommendation] = []
    ts_str = ctx.observation_timestamp.isoformat()
    quality = "INCOMPLETE" if ctx.missing_information else "COMPLETE"
    triggered_ids = {r.get("rule_id") for r in ctx.triggered_safety_rules}

    # 1. Data quality warnings (missing/stale inputs are NEVER treated as safe)
    if ctx.missing_information or "DATA_STALE" in triggered_ids:
        details = list(ctx.missing_information)
        if "DATA_STALE" in triggered_ids:
            details.append("observation timestamp exceeds freshness threshold")
        recs.append(
            Recommendation(
                recommendation_id=_rec_id(),
                aircraft_id=ctx.aircraft_id,
                simulation_id=ctx.simulation_id,
                category=RecommendationCategory.DATA_QUALITY_WARNING,
                severity=RecommendationSeverity.MODERATE,
                title="Incomplete or stale operational data",
                summary=f"Missing/stale inputs detected: {', '.join(details)}.",
                explanation=build_explanation(
                    what_was_detected=f"Data quality gaps: {', '.join(details)}.",
                    why_it_matters="Missing or stale telemetry cannot be interpreted as proof of safe flight conditions.",
                    supporting_observations=details,
                    source_timestamps=[ts_str],
                    confidence_or_uncertainty="Reduced confidence due to unavailable inputs.",
                    suggested_next_step="Verify provider connectivity and refresh aircraft telemetry/weather before acting.",
                ),
                supporting_factors=details,
                suggested_action="Verify and refresh missing telemetry or provider feeds.",
                confidence_score=0.95,
                data_quality="INCOMPLETE",
                source_references=[ctx.data_source, "safety_engine"],
                provider_used=provider_used,
            )
        )

    # 2. Fuel & Diversion consideration
    if (
        "FUEL_CRITICAL" in triggered_ids
        or "FUEL_LOW" in triggered_ids
        or "FUEL_INSUFFICIENT_ROUTE" in triggered_ids
    ):
        is_crit = "FUEL_CRITICAL" in triggered_ids
        sev = (
            RecommendationSeverity.CRITICAL
            if is_crit
            else RecommendationSeverity.HIGH
        )
        candidate = (
            ctx.nearby_diversion_candidates[0]
            if ctx.nearby_diversion_candidates
            else None
        )
        factors = [
            f"Fuel remaining: {round(ctx.fuel_remaining_kg)} kg"
            if ctx.fuel_remaining_kg is not None
            else "Fuel remaining unavailable",
        ]
        if ctx.estimated_fuel_at_destination_kg is not None:
            factors.append(
                f"Estimated fuel at destination: {round(ctx.estimated_fuel_at_destination_kg)} kg"
            )
        if ctx.reserve_fuel_kg is not None:
            factors.append(f"Reserve fuel threshold: {round(ctx.reserve_fuel_kg)} kg")

        if candidate:
            factors.append(
                f"Nearest reference candidate: {candidate['ident']} ({candidate.get('distance_nm', '--')} NM)"
            )
            recs.append(
                Recommendation(
                    recommendation_id=_rec_id(),
                    aircraft_id=ctx.aircraft_id,
                    simulation_id=ctx.simulation_id,
                    category=RecommendationCategory.DIVERSION_CONSIDERATION,
                    severity=sev,
                    title=f"Consider diversion candidate {candidate['ident']}",
                    summary=(
                        f"Estimated fuel margin is below reserve threshold. "
                        f"Reference airport {candidate['ident']} is {candidate.get('distance_nm', '--')} NM away."
                    ),
                    explanation=build_explanation(
                        what_was_detected="Estimated fuel shortfall relative to destination/reserve threshold.",
                        why_it_matters="Operating below planned reserve reduces diversion margin and increases safety risk.",
                        supporting_observations=factors,
                        source_timestamps=[ts_str],
                        confidence_or_uncertainty="Based on constant cruise fuel-flow model and reference airport database.",
                        suggested_next_step=(
                            f"Dispatcher review of {candidate['ident']} ({candidate.get('name', '')}) "
                            "runway, weather, and operational suitability."
                        ),
                    ),
                    supporting_factors=factors,
                    suggested_action=f"Review diversion suitability for {candidate['ident']}.",
                    confidence_score=0.78,
                    data_quality=quality,
                    source_references=[ctx.data_source, "fuel_engine", "ourairports"],
                    highlight_airport_ident=candidate["ident"],
                    provider_used=provider_used,
                )
            )
        else:
            recs.append(
                Recommendation(
                    recommendation_id=_rec_id(),
                    aircraft_id=ctx.aircraft_id,
                    simulation_id=ctx.simulation_id,
                    category=RecommendationCategory.FUEL_CAUTION,
                    severity=sev,
                    title="Fuel margin below threshold",
                    summary="Estimated remaining fuel is low or below route reserve.",
                    explanation=build_explanation(
                        what_was_detected="Fuel safety rule triggered.",
                        why_it_matters="Insufficient fuel margin limits options for holding or diversion.",
                        supporting_observations=factors,
                        source_timestamps=[ts_str],
                        confidence_or_uncertainty="Estimate uses constant cruise burn assumption.",
                        suggested_next_step="Review current fuel state and identify suitable alternate airports.",
                    ),
                    supporting_factors=factors,
                    suggested_action="Review fuel endurance and evaluate nearby alternates.",
                    confidence_score=0.82,
                    data_quality=quality,
                    source_references=[ctx.data_source, "fuel_engine"],
                    provider_used=provider_used,
                )
            )
    elif "FUEL_CAUTION" in triggered_ids:
        recs.append(
            Recommendation(
                recommendation_id=_rec_id(),
                aircraft_id=ctx.aircraft_id,
                simulation_id=ctx.simulation_id,
                category=RecommendationCategory.FUEL_CAUTION,
                severity=RecommendationSeverity.MODERATE,
                title="Monitor fuel endurance margin",
                summary=f"Fuel level ({ctx.fuel_percentage}%) is in the caution band.",
                explanation=build_explanation(
                    what_was_detected="FUEL_CAUTION threshold reached (< 35% or < 120 min endurance).",
                    why_it_matters="Early awareness allows proactive planning before reserve margins narrow.",
                    supporting_observations=[f"Fuel percentage: {ctx.fuel_percentage}%"],
                    source_timestamps=[ts_str],
                    confidence_or_uncertainty="Simulated/estimated fuel model.",
                    suggested_next_step="Continue monitoring burn rate relative to destination ETA.",
                ),
                supporting_factors=[f"Fuel percentage: {ctx.fuel_percentage}%"],
                suggested_action="Monitor fuel burn and confirm alternate weather.",
                confidence_score=0.8,
                data_quality=quality,
                source_references=[ctx.data_source, "fuel_engine"],
                provider_used=provider_used,
            )
        )

    # 3. Traffic awareness (from deterministic conflict detection)
    if "CONFLICT_ADVISORY" in triggered_ids:
        conflict_rules = [
            r for r in ctx.triggered_safety_rules if r.get("rule_id") == "CONFLICT_ADVISORY"
        ]
        obs = [r.get("reason", "Proximity detected") for r in conflict_rules]
        recs.append(
            Recommendation(
                recommendation_id=_rec_id(),
                aircraft_id=ctx.aircraft_id,
                simulation_id=ctx.simulation_id,
                category=RecommendationCategory.TRAFFIC_AWARENESS,
                severity=RecommendationSeverity.HIGH,
                title="Advisory traffic proximity detected",
                summary="Another aircraft is within educational horizontal/vertical proximity thresholds.",
                explanation=build_explanation(
                    what_was_detected="CONFLICT_ADVISORY rule triggered.",
                    why_it_matters="Reduced separation requires human situational awareness.",
                    supporting_observations=obs,
                    source_timestamps=[ts_str],
                    confidence_or_uncertainty="Educational advisory only — NOT certified TCAS/collision avoidance.",
                    suggested_next_step="Review relative positions and altitudes on the airspace map.",
                ),
                supporting_factors=obs,
                suggested_action="Verify separation visually on the airspace map.",
                confidence_score=0.85,
                data_quality=quality,
                source_references=[ctx.data_source, "safety_engine"],
                provider_used=provider_used,
            )
        )

    # 4. Weather caution (METAR observations strictly distinguished from TAF forecasts)
    adverse_tokens = ("TS", "SQ", "FC", "VA", "FG", "+RA", "+SN", "WS")
    for wx in ctx.weather_observations:
        raw = str(wx.get("metar") or "").upper()
        if any(tok in raw for tok in adverse_tokens):
            station = wx.get("station_id", "UNKNOWN")
            recs.append(
                Recommendation(
                    recommendation_id=_rec_id(),
                    aircraft_id=ctx.aircraft_id,
                    simulation_id=ctx.simulation_id,
                    category=RecommendationCategory.WEATHER_CAUTION,
                    severity=RecommendationSeverity.MODERATE,
                    title=f"Adverse METAR reported at {station}",
                    summary=f"Observed METAR at {station} contains adverse weather indicator.",
                    explanation=build_explanation(
                        what_was_detected=f"METAR observation at {station}: {raw}",
                        why_it_matters="Observed adverse weather may affect approach, landing, or diversion planning.",
                        supporting_observations=[f"METAR (observed): {raw}"],
                        source_timestamps=[str(wx.get("observation_time") or ts_str)],
                        confidence_or_uncertainty="Surface observation (METAR) reflects station conditions at observation time only.",
                        suggested_next_step="Review latest TAF forecast and confirm alternate airport availability.",
                    ),
                    supporting_factors=[f"METAR {station}: {raw}"],
                    suggested_action=f"Check TAF forecast and alternates near {station}.",
                    confidence_score=0.8,
                    data_quality=quality,
                    source_references=["aviationweather.gov:metar"],
                    highlight_airport_ident=station if station != "UNKNOWN" else None,
                    provider_used=provider_used,
                )
            )

    for taf in ctx.weather_forecasts:
        raw = str(taf.get("raw_taf") or "").upper()
        if any(tok in raw for tok in adverse_tokens):
            station = taf.get("station_id", "UNKNOWN")
            recs.append(
                Recommendation(
                    recommendation_id=_rec_id(),
                    aircraft_id=ctx.aircraft_id,
                    simulation_id=ctx.simulation_id,
                    category=RecommendationCategory.WEATHER_CAUTION,
                    severity=RecommendationSeverity.LOW,
                    title=f"Adverse TAF forecast at {station}",
                    summary=f"Terminal forecast (TAF) at {station} indicates potential adverse weather.",
                    explanation=build_explanation(
                        what_was_detected=f"TAF forecast at {station}: {raw}",
                        why_it_matters="Forecast conditions help anticipate potential arrival or alternate restrictions.",
                        supporting_observations=[f"TAF (forecast): {raw}"],
                        source_timestamps=[str(taf.get("issue_time") or ts_str)],
                        confidence_or_uncertainty="TAF is a forecast, not a confirmed current observation (METAR).",
                        suggested_next_step="Monitor updated METAR observations prior to arrival.",
                    ),
                    supporting_factors=[f"TAF {station}: {raw}"],
                    suggested_action=f"Monitor updated METARs for {station}.",
                    confidence_score=0.72,
                    data_quality=quality,
                    source_references=["aviationweather.gov:taf"],
                    highlight_airport_ident=station if station != "UNKNOWN" else None,
                    provider_used=provider_used,
                )
            )

    # 5. Normal operation (do NOT fabricate advice when no concern exists)
    if not recs:
        recs.append(
            Recommendation(
                recommendation_id=_rec_id(),
                aircraft_id=ctx.aircraft_id,
                simulation_id=ctx.simulation_id,
                category=RecommendationCategory.NO_ACTION_REQUIRED,
                severity=RecommendationSeverity.INFO,
                title="No immediate advisory triggered",
                summary=(
                    f"No actionable fuel, route, traffic, or weather rules triggered "
                    f"for {ctx.aircraft_id} based on currently available data."
                ),
                explanation=build_explanation(
                    what_was_detected="All evaluated deterministic rules returned within nominal prototype bounds.",
                    why_it_matters="Avoids unnecessary alert fatigue when no actionable issue is detected.",
                    supporting_observations=[
                        f"Safety risk score: {ctx.safety_risk_score}/100 ({ctx.safety_risk_level})",
                        f"Data quality: {quality}",
                    ],
                    source_timestamps=[ts_str],
                    confidence_or_uncertainty=(
                        "Absence of triggered rules does NOT guarantee flight safety; "
                        "only available prototype inputs were evaluated."
                    ),
                    suggested_next_step="Continue routine monitoring.",
                ),
                supporting_factors=[
                    f"Safety score: {ctx.safety_risk_score}/100",
                    f"Data quality: {quality}",
                ],
                suggested_action="Continue routine monitoring.",
                confidence_score=0.9,
                data_quality=quality,
                source_references=[ctx.data_source, "safety_engine"],
                provider_used=provider_used,
                created_at=datetime.now(tz=timezone.utc),
                status=RecommendationStatus.OPEN,
            )
        )

    return recs
