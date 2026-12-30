"""Builds validated DecisionContext from existing SkyGuard modules."""

from datetime import datetime, timezone

from app.agents.decision_support.models import DecisionContext
from app.aviation.fuel_engine import (
    compute_endurance_seconds,
    compute_fuel_consumed,
    compute_fuel_percentage,
)
from app.database.airport_db_repository import AirportDBRepository
from app.models.safety import SafetyAssessment


def build_decision_context(
    *,
    aircraft_id: str,
    data_source: str,
    latitude: float | None,
    longitude: float | None,
    altitude_ft: float | None,
    groundspeed_kts: float | None,
    flight_phase: str | None,
    origin_icao: str | None,
    destination_icao: str | None,
    distance_remaining_nm: float | None,
    fuel_capacity_kg: float | None,
    fuel_remaining_kg: float | None,
    fuel_flow_kg_per_hour: float | None,
    safety_assessment: SafetyAssessment | None = None,
    simulation_id: str | None = None,
    reserve_minutes: float = 45.0,
    weather_observations: list[dict] | None = None,
    weather_forecasts: list[dict] | None = None,
    airport_repo: AirportDBRepository | None = None,
) -> DecisionContext:
    pct = (
        compute_fuel_percentage(fuel_remaining_kg, fuel_capacity_kg)
        if fuel_remaining_kg is not None and fuel_capacity_kg and fuel_remaining_kg <= fuel_capacity_kg
        else None
    )
    endurance = compute_endurance_seconds(fuel_remaining_kg, fuel_flow_kg_per_hour)

    reserve_kg = (
        round(fuel_flow_kg_per_hour * (reserve_minutes / 60.0), 1)
        if fuel_flow_kg_per_hour is not None
        else None
    )
    fuel_at_dest = None
    if (
        fuel_remaining_kg is not None
        and distance_remaining_nm is not None
        and groundspeed_kts is not None
        and groundspeed_kts > 0
        and fuel_flow_kg_per_hour is not None
    ):
        dur_s = (distance_remaining_nm / groundspeed_kts) * 3600.0
        trip = compute_fuel_consumed(fuel_flow_kg_per_hour, dur_s) or 0.0
        fuel_at_dest = round(fuel_remaining_kg - trip, 1)

    candidates: list[dict] = []
    if (
        airport_repo is not None
        and airport_repo.is_available
        and latitude is not None
        and longitude is not None
    ):
        nearby = airport_repo.find_nearby(
            lat=latitude,
            lon=longitude,
            radius_nm=300.0,
            airport_type="large_airport,medium_airport",
            limit=5,
        )
        candidates = [
            {
                "ident": ap.ident,
                "icao_code": ap.icao_code,
                "name": ap.name,
                "distance_nm": ap.distance_nm,
                "type": ap.type,
            }
            for ap in nearby.items
            if ap.ident != (origin_icao or "").upper()
        ][:3]

    return DecisionContext(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        data_source=data_source,
        latitude=latitude,
        longitude=longitude,
        altitude_ft=altitude_ft,
        groundspeed_kts=groundspeed_kts,
        flight_phase=flight_phase,
        origin_icao=origin_icao,
        destination_icao=destination_icao,
        distance_remaining_nm=distance_remaining_nm,
        fuel_remaining_kg=fuel_remaining_kg,
        fuel_capacity_kg=fuel_capacity_kg,
        fuel_flow_kg_per_hour=fuel_flow_kg_per_hour,
        fuel_percentage=pct,
        estimated_endurance_seconds=endurance,
        reserve_fuel_kg=reserve_kg,
        estimated_fuel_at_destination_kg=fuel_at_dest,
        safety_risk_level=(
            safety_assessment.overall_risk_level.value if safety_assessment else "INFO"
        ),
        safety_risk_score=safety_assessment.risk_score if safety_assessment else 0,
        triggered_safety_rules=(
            [r.model_dump(mode="json") for r in safety_assessment.triggered_rules]
            if safety_assessment
            else []
        ),
        missing_information=(
            list(safety_assessment.missing_information) if safety_assessment else []
        ),
        weather_observations=list(weather_observations or []),
        weather_forecasts=list(weather_forecasts or []),
        nearby_diversion_candidates=candidates,
        observation_timestamp=datetime.now(tz=timezone.utc),
    )
