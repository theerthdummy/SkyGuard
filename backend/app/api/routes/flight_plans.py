"""Phase 10C FastAPI routes for Flight Planner & Simulation Launch."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.fleet import fleet_repo
from app.api.routes.simulations import manager as sim_manager
from app.database.airport_db_repository import AirportDBRepository
from app.flight_planner.models import (
    CreateFlightPlanRequest,
    FlightPlan,
    FlightPlanValidationResponse,
    LaunchSimulationResponse,
    PlanValidationStatus,
    UpdateFlightPlanRequest,
)
from app.flight_planner.repository import FlightPlanRepository
from app.flight_planner.validator import validate_flight_plan
from app.models.simulation import CreateSimulationRequest, SimulationAircraftConfig

router = APIRouter(tags=["flight-plans"])
plan_repo = FlightPlanRepository()
airport_repo = AirportDBRepository()


@router.post("/validate", response_model=FlightPlanValidationResponse)
def validate_plan_endpoint(req: CreateFlightPlanRequest) -> FlightPlanValidationResponse:
    ac = fleet_repo.get(req.aircraft_id)
    res, _, _ = validate_flight_plan(req, ac, airport_repo)
    return res


@router.get("", response_model=list[FlightPlan])
def list_flight_plans(q: str | None = Query(default=None)) -> list[FlightPlan]:
    return plan_repo.list_all(q=q)


@router.get("/{plan_id}", response_model=FlightPlan)
def get_flight_plan(plan_id: str) -> FlightPlan:
    plan = plan_repo.get(plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flight plan '{plan_id}' not found.",
        )
    return plan


@router.post("", response_model=FlightPlan, status_code=status.HTTP_201_CREATED)
def create_flight_plan(req: CreateFlightPlanRequest) -> FlightPlan:
    ac = fleet_repo.get(req.aircraft_id)
    if ac is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fleet aircraft '{req.aircraft_id}' not found.",
        )
    val_res, total_nm, geojson = validate_flight_plan(req, ac, airport_repo)
    now = datetime.now(tz=timezone.utc)
    plan = FlightPlan(
        plan_id=f"fp-{uuid.uuid4().hex[:8]}",
        name=req.name.strip(),
        aircraft_id=ac.aircraft_id,
        aircraft_registration=ac.registration,
        callsign=(req.callsign or ac.callsign or ac.registration or ac.aircraft_id).upper(),
        departure_icao=req.departure_icao.strip().upper(),
        destination_icao=req.destination_icao.strip().upper(),
        departure_runway=req.departure_runway,
        destination_runway=req.destination_runway,
        waypoints=req.waypoints,
        planned_departure_time=req.planned_departure_time,
        cruise_altitude_ft=req.cruise_altitude_ft,
        cruise_speed_kts=req.cruise_speed_kts or ac.characteristics.cruise_speed_kts,
        initial_fuel_kg=req.initial_fuel_kg,
        payload_kg=req.payload_kg,
        total_distance_nm=total_nm,
        route_geojson=geojson,
        validation_status=val_res.status,
        validation_summary=val_res,
        aircraft_snapshot=ac.model_dump(mode="json"),
        notes=req.notes,
        created_at=now,
        updated_at=now,
    )
    return plan_repo.save(plan)


@router.patch("/{plan_id}", response_model=FlightPlan)
def update_flight_plan(plan_id: str, req: UpdateFlightPlanRequest) -> FlightPlan:
    existing = plan_repo.get(plan_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flight plan '{plan_id}' not found.",
        )
    patch = req.model_dump(exclude_unset=True)
    merged = CreateFlightPlanRequest(
        name=patch.get("name", existing.name),
        aircraft_id=patch.get("aircraft_id", existing.aircraft_id),
        callsign=patch.get("callsign", existing.callsign),
        departure_icao=(patch.get("departure_icao") or existing.departure_icao).upper(),
        destination_icao=(patch.get("destination_icao") or existing.destination_icao).upper(),
        departure_runway=patch.get("departure_runway", existing.departure_runway),
        destination_runway=patch.get("destination_runway", existing.destination_runway),
        waypoints=patch.get("waypoints", existing.waypoints),
        planned_departure_time=patch.get("planned_departure_time", existing.planned_departure_time),
        cruise_altitude_ft=patch.get("cruise_altitude_ft", existing.cruise_altitude_ft),
        cruise_speed_kts=patch.get("cruise_speed_kts", existing.cruise_speed_kts),
        initial_fuel_kg=patch.get("initial_fuel_kg", existing.initial_fuel_kg),
        payload_kg=patch.get("payload_kg", existing.payload_kg),
        notes=patch.get("notes", existing.notes),
    )
    ac = fleet_repo.get(merged.aircraft_id)
    val_res, total_nm, geojson = validate_flight_plan(merged, ac, airport_repo)
    updated = existing.model_copy(
        update={
            "name": merged.name,
            "aircraft_id": merged.aircraft_id,
            "aircraft_registration": ac.registration if ac else existing.aircraft_registration,
            "callsign": merged.callsign,
            "departure_icao": merged.departure_icao,
            "destination_icao": merged.destination_icao,
            "departure_runway": merged.departure_runway,
            "destination_runway": merged.destination_runway,
            "waypoints": merged.waypoints,
            "planned_departure_time": merged.planned_departure_time,
            "cruise_altitude_ft": merged.cruise_altitude_ft,
            "cruise_speed_kts": merged.cruise_speed_kts,
            "initial_fuel_kg": merged.initial_fuel_kg,
            "payload_kg": merged.payload_kg,
            "total_distance_nm": total_nm,
            "route_geojson": geojson,
            "validation_status": val_res.status,
            "validation_summary": val_res,
            "notes": merged.notes,
            "updated_at": datetime.now(tz=timezone.utc),
        }
    )
    return plan_repo.save(updated)


@router.post("/{plan_id}/duplicate", response_model=FlightPlan, status_code=status.HTTP_201_CREATED)
def duplicate_flight_plan(plan_id: str) -> FlightPlan:
    copy = plan_repo.duplicate(plan_id)
    if copy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flight plan '{plan_id}' not found.",
        )
    return copy


@router.delete("/{plan_id}")
def delete_flight_plan(plan_id: str) -> dict:
    if not plan_repo.delete(plan_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flight plan '{plan_id}' not found.",
        )
    return {"deleted": True, "plan_id": plan_id}


@router.post("/{plan_id}/launch-simulation", response_model=LaunchSimulationResponse)
def launch_simulation_from_plan(plan_id: str) -> LaunchSimulationResponse:
    """Explicitly launch an isolated simulation from a non-INVALID saved flight plan."""
    plan = plan_repo.get(plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flight plan '{plan_id}' not found.",
        )
    if plan.validation_status == PlanValidationStatus.INVALID:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot launch simulation from an INVALID flight plan.",
        )

    snap = plan.aircraft_snapshot or {}
    ch = snap.get("characteristics") or {}
    pf = snap.get("performance") or {}
    cap = float(ch.get("max_fuel_capacity_kg") or plan.initial_fuel_kg or 19000.0)
    fuel_rem = min(float(plan.initial_fuel_kg or cap * 0.6), cap)
    flow = float(pf.get("fuel_flow_cruise_kg_per_hour") or 2400.0)
    spd = float(plan.cruise_speed_kts or ch.get("cruise_speed_kts") or 440.0)
    alt = float(plan.cruise_altitude_ft or 34000.0)

    inst = sim_manager.create(
        CreateSimulationRequest(
            name=f"{plan.name} ({plan.departure_icao} -> {plan.destination_icao})",
            speed_multiplier=20.0,
            aircraft_configs=[
                SimulationAircraftConfig(
                    aircraft_id=plan.aircraft_id,
                    callsign=plan.callsign or plan.aircraft_id,
                    origin_icao=plan.departure_icao,
                    destination_icao=plan.destination_icao,
                    cruise_altitude_ft=alt,
                    cruise_speed_kts=spd,
                    fuel_capacity_kg=cap,
                    fuel_remaining_kg=fuel_rem,
                    fuel_flow_kg_per_hour=flow,
                )
            ],
        )
    )
    return LaunchSimulationResponse(
        simulation_id=inst.simulation_id,
        run_id=inst.run_id,
        plan_id=plan.plan_id,
        aircraft_id=plan.aircraft_id,
        departure_icao=plan.departure_icao,
        destination_icao=plan.destination_icao,
        status=inst.status.value,
    )
