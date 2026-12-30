"""Phase 4 FastAPI routes for AI-Assisted Flight Decision Support."""

from fastapi import APIRouter, HTTPException, Query, status

from app.agents.decision_support.context_builder import build_decision_context
from app.agents.decision_support.models import (
    AircraftDecisionSummaryResponse,
    AssessDecisionRequest,
    Recommendation,
    RecommendationCategory,
    RecommendationListResponse,
    RecommendationSeverity,
    RecommendationStatus,
    UpdateRecommendationStatusRequest,
)
from app.agents.decision_support.service import DecisionSupportService
from app.api.routes.aircraft import registry as aircraft_registry
from app.api.routes.safety import safety_engine
from app.api.routes.simulations import manager as sim_manager
from app.api.routes.weather import weather_service
from app.database.airport_db_repository import AirportDBRepository

router = APIRouter(tags=["decision-support"])
service = DecisionSupportService()
airport_repo = AirportDBRepository()


@router.post(
    "/assess/{aircraft_id}",
    response_model=RecommendationListResponse,
)
def assess_decision_support(
    aircraft_id: str,
    req: AssessDecisionRequest | None = None,
) -> RecommendationListResponse:
    body = req or AssessDecisionRequest()

    # Check active simulation first if simulation_id is specified
    if body.simulation_id:
        inst = sim_manager.get(body.simulation_id)
        if inst is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Simulation '{body.simulation_id}' not found.",
            )
        inst.sync_clock()
        ac = inst.aircraft.get(aircraft_id)
        if ac is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Aircraft '{aircraft_id}' not found in simulation '{body.simulation_id}'.",
            )
        others = [
            {
                "aircraft_id": o.aircraft_id,
                "latitude": o.latitude,
                "longitude": o.longitude,
                "altitude_ft": o.altitude_ft,
            }
            for o in inst.aircraft.values()
            if o.aircraft_id != ac.aircraft_id
        ]
        safety = safety_engine.evaluate_aircraft(
            aircraft_id=ac.aircraft_id,
            source=ac.source,
            latitude=ac.latitude,
            longitude=ac.longitude,
            altitude_ft=ac.altitude_ft,
            groundspeed_kts=ac.groundspeed_kts,
            flight_phase=ac.flight_phase.value,
            origin_icao=ac.origin_icao,
            destination_icao=ac.destination_icao,
            fuel_capacity_kg=ac.fuel_capacity_kg,
            fuel_remaining_kg=ac.fuel_remaining_kg,
            fuel_flow_kg_per_hour=ac.fuel_flow_kg_per_hour,
            simulation_id=body.simulation_id,
            route_distance_nm=body.route_distance_nm or ac.distance_remaining_nm,
            reserve_minutes=body.reserve_minutes,
            other_aircraft=others,
        )
        wx_obs = list(body.weather_observations or [])
        if not wx_obs:
            from datetime import datetime, timezone
            now_utc = datetime.now(tz=timezone.utc)
            for icao in (ac.origin_icao, ac.destination_icao):
                if not icao:
                    continue
                hist = weather_service.get_historical_weather(icao, now_utc)
                if hist is not None:
                    wx_obs.append(hist.model_dump(mode="json"))

        ctx = build_decision_context(
            aircraft_id=ac.aircraft_id,
            simulation_id=body.simulation_id,
            data_source=ac.source,
            latitude=ac.latitude,
            longitude=ac.longitude,
            altitude_ft=ac.altitude_ft,
            groundspeed_kts=ac.groundspeed_kts,
            flight_phase=ac.flight_phase.value,
            origin_icao=ac.origin_icao,
            destination_icao=ac.destination_icao,
            distance_remaining_nm=body.route_distance_nm or ac.distance_remaining_nm,
            fuel_capacity_kg=ac.fuel_capacity_kg,
            fuel_remaining_kg=ac.fuel_remaining_kg,
            fuel_flow_kg_per_hour=ac.fuel_flow_kg_per_hour,
            safety_assessment=safety,
            reserve_minutes=body.reserve_minutes,
            weather_observations=wx_obs,
            weather_forecasts=body.weather_forecasts,
            airport_repo=airport_repo,
        )
    else:
        state = aircraft_registry.get_by_id(aircraft_id) or aircraft_registry.get_by_icao24(
            aircraft_id
        )
        if state is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Aircraft '{aircraft_id}' not found.",
            )
        safety = safety_engine.evaluate_aircraft(
            aircraft_id=state.identity.aircraft_id,
            source=state.source.value,
            latitude=state.position.latitude,
            longitude=state.position.longitude,
            altitude_ft=state.position.altitude_ft,
            groundspeed_kts=state.position.groundspeed_kts,
            flight_phase=state.flight.flight_phase.value,
            origin_icao=state.flight.origin_icao,
            destination_icao=state.flight.destination_icao,
            fuel_capacity_kg=state.fuel.fuel_capacity_kg,
            fuel_remaining_kg=state.fuel.fuel_remaining_kg,
            fuel_flow_kg_per_hour=state.fuel.fuel_flow_kg_per_hour,
            route_distance_nm=body.route_distance_nm,
            reserve_minutes=body.reserve_minutes,
        )
        ctx = build_decision_context(
            aircraft_id=state.identity.aircraft_id,
            data_source=state.source.value,
            latitude=state.position.latitude,
            longitude=state.position.longitude,
            altitude_ft=state.position.altitude_ft,
            groundspeed_kts=state.position.groundspeed_kts,
            flight_phase=state.flight.flight_phase.value,
            origin_icao=state.flight.origin_icao,
            destination_icao=state.flight.destination_icao,
            distance_remaining_nm=body.route_distance_nm,
            fuel_capacity_kg=state.fuel.fuel_capacity_kg,
            fuel_remaining_kg=state.fuel.fuel_remaining_kg,
            fuel_flow_kg_per_hour=state.fuel.fuel_flow_kg_per_hour,
            safety_assessment=safety,
            reserve_minutes=body.reserve_minutes,
            weather_observations=body.weather_observations,
            weather_forecasts=body.weather_forecasts,
            airport_repo=airport_repo,
        )

    recs = service.assess(ctx)
    return RecommendationListResponse(
        items=recs,
        total=len(recs),
        provider_status=service.provider_status,
    )


@router.get("/recommendations", response_model=RecommendationListResponse)
def list_recommendations(
    aircraft_id: str | None = Query(default=None),
    simulation_id: str | None = Query(default=None),
    severity: RecommendationSeverity | None = Query(default=None),
    category: RecommendationCategory | None = Query(default=None),
    rec_status: RecommendationStatus | None = Query(default=None, alias="status"),
) -> RecommendationListResponse:
    items = service.list_recommendations(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        severity=severity,
        category=category,
        status=rec_status,
    )
    return RecommendationListResponse(
        items=items,
        total=len(items),
        provider_status=service.provider_status,
    )


@router.get("/recommendations/{recommendation_id}", response_model=Recommendation)
def get_recommendation(recommendation_id: str) -> Recommendation:
    rec = service.get_recommendation(recommendation_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recommendation '{recommendation_id}' not found.",
        )
    return rec


@router.patch(
    "/recommendations/{recommendation_id}/status",
    response_model=Recommendation,
)
def update_recommendation_status(
    recommendation_id: str,
    req: UpdateRecommendationStatusRequest,
) -> Recommendation:
    updated = service.update_status(recommendation_id, req.status)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recommendation '{recommendation_id}' not found.",
        )
    return updated


@router.get(
    "/aircraft/{aircraft_id}/summary",
    response_model=AircraftDecisionSummaryResponse,
)
def get_aircraft_decision_summary(
    aircraft_id: str,
) -> AircraftDecisionSummaryResponse:
    return service.aircraft_summary(aircraft_id)
