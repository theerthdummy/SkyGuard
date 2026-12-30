"""FastAPI routes for Phase 1B Aircraft State Engine."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.performance import performance_registry
from app.aviation.fuel_engine import build_fuel_state, calculate_route_fuel
from app.models.aircraft import (
    AircraftListResponse,
    AircraftSource,
    AircraftState,
    CreateSimulatedAircraftRequest,
    FlightStatus,
    UpdateAircraftStateRequest,
)
from app.models.performance import (
    AircraftPerformanceConfig,
    FuelCalculationRequest,
    FuelCalculationResponse,
    FuelStateModel,
)
from app.simulation.aircraft_registry import (
    AircraftRegistry,
    DuplicateAircraftError,
    ImmutableSourceError,
    InvalidAirportReferenceError,
)

router = APIRouter(tags=["aircraft"])
registry = AircraftRegistry()
registry.seed_initial_sg302()


@router.post("", response_model=AircraftState, status_code=status.HTTP_201_CREATED)
def create_simulated_aircraft(req: CreateSimulatedAircraftRequest) -> AircraftState:
    """Create and register a SIMULATED aircraft (REAL aircraft cannot be created here)."""
    try:
        return registry.create_simulated(req)
    except DuplicateAircraftError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except InvalidAirportReferenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )


@router.get("", response_model=AircraftListResponse)
def list_aircraft(
    source: AircraftSource | None = Query(default=None),
    flight_status: FlightStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> AircraftListResponse:
    """List registered aircraft with optional source/status filtering and pagination."""
    return registry.list_aircraft(
        source=source,
        flight_status=flight_status,
        page=page,
        page_size=page_size,
    )


@router.get("/{aircraft_id}", response_model=AircraftState)
def get_aircraft(aircraft_id: str) -> AircraftState:
    """Retrieve a single aircraft state by aircraft_id or ICAO24."""
    state = registry.get_by_id(aircraft_id) or registry.get_by_icao24(aircraft_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )
    return state


@router.patch("/{aircraft_id}/state", response_model=AircraftState)
def update_aircraft_state(
    aircraft_id: str, patch: UpdateAircraftStateRequest
) -> AircraftState:
    """Update a SIMULATED aircraft's position, fuel, or flight state."""
    try:
        updated = registry.update_state(aircraft_id, patch)
    except ImmutableSourceError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except (InvalidAirportReferenceError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )

    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )
    return updated


@router.delete("/{aircraft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_aircraft(aircraft_id: str) -> None:
    """Delete a SIMULATED aircraft. REAL provider observations cannot be deleted."""
    try:
        removed = registry.remove(aircraft_id)
    except ImmutableSourceError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )


@router.get("/{aircraft_id}/fuel", response_model=FuelStateModel)
def get_aircraft_fuel(aircraft_id: str) -> FuelStateModel:
    """Return derived fuel state snapshot (never fabricates fuel for REAL aircraft)."""
    state = registry.get_by_id(aircraft_id) or registry.get_by_icao24(aircraft_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )
    return build_fuel_state(state, performance_registry)


@router.post("/{aircraft_id}/fuel/calculate", response_model=FuelCalculationResponse)
def calculate_aircraft_fuel(
    aircraft_id: str, req: FuelCalculationRequest
) -> FuelCalculationResponse:
    """Estimate trip fuel, reserve fuel, and destination fuel margin."""
    state = registry.get_by_id(aircraft_id) or registry.get_by_icao24(aircraft_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )

    resolved_dist = None
    if req.distance_nm is None and req.route_id:
        from app.api.routes.navigation import engine as nav_engine
        route = nav_engine.get_route(req.route_id)
        if route is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Route '{req.route_id}' not found.",
            )
        resolved_dist = route.total_distance_nm

    return calculate_route_fuel(
        state, req, performance_registry, resolved_distance_nm=resolved_dist
    )


@router.get("/{aircraft_id}/performance", response_model=AircraftPerformanceConfig)
def get_aircraft_performance(aircraft_id: str) -> AircraftPerformanceConfig:
    """Retrieve the performance configuration assigned to an aircraft."""
    state = registry.get_by_id(aircraft_id) or registry.get_by_icao24(aircraft_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )
    cfg = performance_registry.get(state.identity.aircraft_type)
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"No performance configuration registered for aircraft type "
                f"'{state.identity.aircraft_type}'."
            ),
        )
    return cfg
