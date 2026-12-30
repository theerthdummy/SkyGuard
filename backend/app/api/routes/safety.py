"""Phase 3 FastAPI routes for Aviation Safety Intelligence Engine."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.aircraft import registry as aircraft_registry
from app.api.routes.simulations import manager as sim_manager
from app.models.safety import (
    SafetyAssessment,
    SafetyAssessRequest,
    SafetyEvent,
    SafetyEventsResponse,
    SafetyEventStatus,
    SafetyRulesResponse,
    UpdateSafetyEventStatusRequest,
)
from app.safety.engine import SafetyEngine

router = APIRouter(tags=["safety"])
safety_engine = SafetyEngine()


@router.get("/rules", response_model=SafetyRulesResponse)
def list_safety_rules() -> SafetyRulesResponse:
    rules = safety_engine.list_rules()
    return SafetyRulesResponse(rules=rules, total=len(rules))


@router.post("/assess", response_model=SafetyAssessment)
def assess_aircraft_safety(req: SafetyAssessRequest) -> SafetyAssessment:
    # Check active simulation first if simulation_id provided
    if req.simulation_id:
        inst = sim_manager.get(req.simulation_id)
        if inst is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Simulation '{req.simulation_id}' not found.",
            )
        inst.sync_clock()
        ac = inst.aircraft.get(req.aircraft_id)
        if ac is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Aircraft '{req.aircraft_id}' not found in simulation '{req.simulation_id}'.",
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
        ] if req.include_conflict_check else None

        return safety_engine.evaluate_aircraft(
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
            simulation_id=req.simulation_id,
            route_distance_nm=req.route_distance_nm or ac.distance_remaining_nm,
            reserve_minutes=req.reserve_minutes,
            other_aircraft=others,
        )

    # Otherwise evaluate Phase 1B registered aircraft
    state = aircraft_registry.get_by_id(req.aircraft_id) or aircraft_registry.get_by_icao24(req.aircraft_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{req.aircraft_id}' not found.",
        )

    return safety_engine.evaluate_aircraft(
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
        route_distance_nm=req.route_distance_nm,
        reserve_minutes=req.reserve_minutes,
    )


@router.get("/aircraft/{aircraft_id}", response_model=SafetyAssessment)
def get_aircraft_safety(aircraft_id: str) -> SafetyAssessment:
    latest = safety_engine.get_latest_assessment(aircraft_id)
    if latest is None:
        # Compute an immediate assessment from the registry if available
        return assess_aircraft_safety(SafetyAssessRequest(aircraft_id=aircraft_id))
    return latest


@router.get("/events", response_model=SafetyEventsResponse)
def list_safety_events(
    aircraft_id: str | None = Query(default=None),
    event_status: SafetyEventStatus | None = Query(default=None, alias="status"),
) -> SafetyEventsResponse:
    items = safety_engine.list_events(aircraft_id=aircraft_id, status=event_status)
    return SafetyEventsResponse(items=items, total=len(items))


@router.get("/events/{event_id}", response_model=SafetyEvent)
def get_safety_event(event_id: str) -> SafetyEvent:
    ev = safety_engine.get_event(event_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Safety event '{event_id}' not found.",
        )
    return ev


@router.patch("/events/{event_id}/status", response_model=SafetyEvent)
def update_safety_event_status(
    event_id: str, req: UpdateSafetyEventStatusRequest
) -> SafetyEvent:
    updated = safety_engine.update_event_status(event_id, req.status)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Safety event '{event_id}' not found.",
        )
    return updated
