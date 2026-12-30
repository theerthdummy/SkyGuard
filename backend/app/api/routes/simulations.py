"""FastAPI routes for Phase 1E deterministic flight simulations."""

from fastapi import APIRouter, HTTPException, status

from app.api.routes.navigation import engine as nav_engine
from app.aviation.navigation_engine import AirportNotFoundError
from app.models.simulation import (
    CreateSimulationRequest,
    SimulationEventsResponse,
    SimulationListResponse,
    SimulationState,
    UpdateSpeedRequest,
)
from app.simulation.engine import SimulationManager

router = APIRouter(tags=["simulations"])
manager = SimulationManager(nav_engine=nav_engine)
manager.seed_default()


def _require_sim(simulation_id: str):
    inst = manager.get(simulation_id)
    if inst is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Simulation '{simulation_id}' not found.",
        )
    return inst


@router.post("", response_model=SimulationState, status_code=status.HTTP_201_CREATED)
def create_simulation(req: CreateSimulationRequest) -> SimulationState:
    try:
        return manager.create(req).snapshot()
    except AirportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )


@router.get("", response_model=SimulationListResponse)
def list_simulations() -> SimulationListResponse:
    return manager.list_all()


@router.get("/{simulation_id}", response_model=SimulationState)
def get_simulation(simulation_id: str) -> SimulationState:
    return _require_sim(simulation_id).snapshot()


@router.post("/{simulation_id}/start", response_model=SimulationState)
def start_simulation(simulation_id: str) -> SimulationState:
    inst = _require_sim(simulation_id)
    inst.start()
    return inst.snapshot()


@router.post("/{simulation_id}/pause", response_model=SimulationState)
def pause_simulation(simulation_id: str) -> SimulationState:
    inst = _require_sim(simulation_id)
    inst.pause()
    return inst.snapshot()


@router.post("/{simulation_id}/resume", response_model=SimulationState)
def resume_simulation(simulation_id: str) -> SimulationState:
    inst = _require_sim(simulation_id)
    inst.resume()
    return inst.snapshot()


@router.post("/{simulation_id}/stop", response_model=SimulationState)
def stop_simulation(simulation_id: str) -> SimulationState:
    inst = _require_sim(simulation_id)
    inst.stop()
    return inst.snapshot()


@router.post("/{simulation_id}/reset", response_model=SimulationState)
def reset_simulation(simulation_id: str) -> SimulationState:
    inst = _require_sim(simulation_id)
    inst.reset()
    return inst.snapshot()


@router.patch("/{simulation_id}/speed", response_model=SimulationState)
def update_simulation_speed(
    simulation_id: str, req: UpdateSpeedRequest
) -> SimulationState:
    inst = _require_sim(simulation_id)
    inst.set_speed(req.speed_multiplier)
    return inst.snapshot()


@router.get("/{simulation_id}/events", response_model=SimulationEventsResponse)
def get_simulation_events(simulation_id: str) -> SimulationEventsResponse:
    inst = _require_sim(simulation_id)
    inst.sync_clock()
    return SimulationEventsResponse(
        simulation_id=simulation_id,
        events=inst.events,
        total=len(inst.events),
    )


@router.get("/failures/catalog")
def get_failure_catalog() -> dict:
    """Return canonical catalog of supported SIMULATED aircraft failures."""
    from app.simulation.failure_catalog import list_failure_catalog

    items = [e.model_dump() for e in list_failure_catalog()]
    return {"items": items, "total": len(items)}


@router.post("/{simulation_id}/aircraft/{aircraft_id}/failure", response_model=SimulationState)
def inject_simulated_failure(
    simulation_id: str,
    aircraft_id: str,
    payload: dict,
) -> SimulationState:
    """Inject a validated SIMULATED failure from the canonical catalog."""
    from app.api.routes.safety import safety_engine
    from app.models.safety import RiskLevel, TriggeredRule
    from app.simulation.failure_catalog import get_failure_entry

    inst = _require_sim(simulation_id)
    ac_existing = inst.aircraft.get(aircraft_id)
    if ac_existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found in simulation '{simulation_id}'.",
        )

    failure_id = str(payload.get("failure_id") or payload.get("failure_type") or "").strip().upper()
    entry = get_failure_entry(failure_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported failure_id '{failure_id}'. Fetch /api/simulations/failures/catalog for valid IDs.",
        )

    from app.simulation.failure_catalog import ImplementationStatus

    if entry.implementation_status != ImplementationStatus.SUPPORTED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Failure '{entry.failure_id}' is marked {entry.implementation_status.value} "
                "and cannot be injected (simulation effect not implemented)."
            ),
        )

    # Prevent duplicate active failure of the same type
    if any(f.get("failure_type") == entry.failure_id for f in ac_existing.active_failures):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Failure '{entry.failure_id}' is already active on '{aircraft_id}'.",
        )

    ac = inst.inject_failure(
        aircraft_id,
        entry.failure_id,
        severity=entry.severity,
        policy=entry.policy,
        description=entry.description,
    )

    # Emit genuine Safety Engine event (triggers Diversion Intelligence when qualifying)
    try:
        sev = RiskLevel(entry.severity)
    except ValueError:
        sev = RiskLevel.HIGH
    rule = TriggeredRule(
        rule_id=entry.safety_event_type,
        category="FAILURE",
        severity=sev,
        score_contribution=60 if sev == RiskLevel.CRITICAL else 35,
        reason=f"[{entry.failure_id}] {entry.description}",
        evidence={"failure_id": entry.failure_id, "policy": entry.policy, "run_id": inst.run_id},
    )
    safety_engine._record_event(ac.aircraft_id, simulation_id, rule, "SIMULATED")

    return inst.snapshot()


@router.delete("/{simulation_id}/aircraft/{aircraft_id}/failure", response_model=SimulationState)
def clear_simulated_failures(simulation_id: str, aircraft_id: str) -> SimulationState:
    inst = _require_sim(simulation_id)
    if inst.clear_failures(aircraft_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found in simulation '{simulation_id}'.",
        )
    return inst.snapshot()
