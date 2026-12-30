"""FastAPI routes for Phase 1C Navigation Engine."""

from fastapi import APIRouter, HTTPException, status

from app.api.routes.aircraft import registry as aircraft_registry
from app.aviation.geo import (
    final_bearing_deg,
    great_circle_distance_nm,
    haversine_distance_nm,
    initial_bearing_deg,
    nm_to_km,
)
from app.aviation.navigation_engine import AirportNotFoundError, NavigationEngine
from app.models.navigation import (
    AircraftNavigationStatusResponse,
    BearingCalculationRequest,
    BearingCalculationResponse,
    CreateRouteRequest,
    DistanceCalculationRequest,
    DistanceCalculationResponse,
    FlightRoute,
    RouteSummaryResponse,
)

router = APIRouter(tags=["navigation"])
engine = NavigationEngine(aircraft_registry=aircraft_registry)


@router.post("/routes", response_model=FlightRoute, status_code=status.HTTP_201_CREATED)
def create_route(req: CreateRouteRequest) -> FlightRoute:
    """Create a geometric great-circle direct or multi-waypoint route."""
    try:
        return engine.plan_route(req)
    except AirportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )


@router.get("/routes/{route_id}", response_model=FlightRoute)
def get_route(route_id: str) -> FlightRoute:
    route = engine.get_route(route_id)
    if route is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route '{route_id}' not found.",
        )
    return route


@router.get("/routes/{route_id}/summary", response_model=RouteSummaryResponse)
def get_route_summary(route_id: str) -> RouteSummaryResponse:
    summary = engine.get_summary(route_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route '{route_id}' not found.",
        )
    return summary


@router.post("/calculate-distance", response_model=DistanceCalculationResponse)
def calculate_distance(req: DistanceCalculationRequest) -> DistanceCalculationResponse:
    hav = haversine_distance_nm(req.lat1, req.lon1, req.lat2, req.lon2)
    gc = great_circle_distance_nm(req.lat1, req.lon1, req.lat2, req.lon2)
    return DistanceCalculationResponse(
        haversine_nm=round(hav, 3),
        great_circle_nm=round(gc, 3),
        distance_km=round(nm_to_km(gc), 3),
    )


@router.post("/calculate-bearing", response_model=BearingCalculationResponse)
def calculate_bearing(req: BearingCalculationRequest) -> BearingCalculationResponse:
    return BearingCalculationResponse(
        initial_bearing_deg=round(
            initial_bearing_deg(req.lat1, req.lon1, req.lat2, req.lon2), 2
        ),
        final_bearing_deg=round(
            final_bearing_deg(req.lat1, req.lon1, req.lat2, req.lon2), 2
        ),
    )


@router.get("/aircraft/{aircraft_id}", response_model=AircraftNavigationStatusResponse)
def get_aircraft_navigation_status(
    aircraft_id: str,
) -> AircraftNavigationStatusResponse:
    nav = engine.get_aircraft_navigation_status(aircraft_id)
    if nav is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aircraft '{aircraft_id}' not found.",
        )
    return nav
