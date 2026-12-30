"""FastAPI routes for Phase 1D Aircraft Performance configurations."""

from fastapi import APIRouter, HTTPException, status

from app.aviation.fuel_engine import (
    DuplicatePerformanceTypeError,
    PerformanceRegistry,
)
from app.models.performance import (
    AircraftPerformanceConfig,
    PerformanceListResponse,
)

router = APIRouter(tags=["performance"])
performance_registry = PerformanceRegistry()


@router.get("/aircraft-types", response_model=PerformanceListResponse)
def list_aircraft_types() -> PerformanceListResponse:
    """List registered aircraft performance configurations."""
    return performance_registry.list_all()


@router.post(
    "/aircraft-types",
    response_model=AircraftPerformanceConfig,
    status_code=status.HTTP_201_CREATED,
)
def create_aircraft_type(
    cfg: AircraftPerformanceConfig,
) -> AircraftPerformanceConfig:
    """Register a new aircraft performance configuration."""
    try:
        return performance_registry.register(cfg)
    except DuplicatePerformanceTypeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/aircraft-types/{aircraft_type}", response_model=AircraftPerformanceConfig)
def get_aircraft_type(aircraft_type: str) -> AircraftPerformanceConfig:
    """Retrieve performance configuration for a specific aircraft type."""
    cfg = performance_registry.get(aircraft_type)
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft performance type '{aircraft_type.upper()}' not found.",
        )
    return cfg
