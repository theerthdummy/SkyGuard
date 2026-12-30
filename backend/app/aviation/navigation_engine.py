"""Standalone Phase 1C Navigation Engine & route store.

Uses great-circle math strictly; never invents real-world navigation fixes
and performs no aircraft movement or fuel burn calculations.
"""

import threading
import uuid
from datetime import datetime, timezone

from app.aviation.geo import (
    final_bearing_deg,
    great_circle_distance_nm,
    initial_bearing_deg,
    interpolate_great_circle,
    nm_to_km,
)
from app.database.airport_db_repository import AirportDBRepository
from app.models.navigation import (
    AircraftNavigationStatusResponse,
    CreateRouteRequest,
    FlightRoute,
    RouteSegment,
    RouteSummaryResponse,
    Waypoint,
    WaypointType,
)
from app.simulation.aircraft_registry import AircraftRegistry


def calculate_eta_seconds(
    distance_nm: float, groundspeed_kts: float | None
) -> float | None:
    """Return estimated duration in seconds, or None if groundspeed <= 0/unavailable."""
    if groundspeed_kts is None or groundspeed_kts <= 0:
        return None
    hours = distance_nm / groundspeed_kts
    return round(hours * 3600.0, 1)


class AirportNotFoundError(ValueError):
    """Raised when an origin or destination airport cannot be resolved in the DB."""


class NavigationEngine:
    """Computes great-circle routes, ETAs, and manages aircraft route assignments."""

    def __init__(
        self,
        airport_repo: AirportDBRepository | None = None,
        aircraft_registry: AircraftRegistry | None = None,
    ) -> None:
        self._airport_repo = airport_repo or AirportDBRepository()
        self._aircraft_registry = aircraft_registry
        self._lock = threading.Lock()
        self._routes: dict[str, FlightRoute] = {}
        self._aircraft_routes: dict[str, str] = {}

    def plan_route(self, req: CreateRouteRequest) -> FlightRoute:
        """Build a geometric great-circle FlightRoute from real airport coordinates."""
        origin_detail = self._airport_repo.get_airport_detail(req.origin_icao)
        if origin_detail is None:
            raise AirportNotFoundError(
                f"Origin airport '{req.origin_icao.upper()}' not found in airport database."
            )
        dest_detail = self._airport_repo.get_airport_detail(req.destination_icao)
        if dest_detail is None:
            raise AirportNotFoundError(
                f"Destination airport '{req.destination_icao.upper()}' not found in airport database."
            )

        orig = origin_detail.airport
        dest = dest_detail.airport

        waypoints: list[Waypoint] = [
            Waypoint(
                waypoint_id=f"wp-0-{orig.ident}",
                identifier=orig.icao_code or orig.ident,
                latitude=orig.latitude,
                longitude=orig.longitude,
                altitude_constraint_ft=orig.elevation_ft,
                waypoint_type=WaypointType.AIRPORT,
                sequence_number=0,
            )
        ]

        for idx, wp in enumerate(req.intermediate_waypoints, start=1):
            waypoints.append(
                Waypoint(
                    waypoint_id=f"wp-{idx}-{wp.identifier.upper()}",
                    identifier=wp.identifier.upper(),
                    latitude=wp.latitude,
                    longitude=wp.longitude,
                    altitude_constraint_ft=wp.altitude_constraint_ft,
                    waypoint_type=wp.waypoint_type,
                    sequence_number=idx,
                )
            )

        waypoints.append(
            Waypoint(
                waypoint_id=f"wp-{len(waypoints)}-{dest.ident}",
                identifier=dest.icao_code or dest.ident,
                latitude=dest.latitude,
                longitude=dest.longitude,
                altitude_constraint_ft=dest.elevation_ft,
                waypoint_type=WaypointType.AIRPORT,
                sequence_number=len(waypoints),
            )
        )

        # Resolve groundspeed from assigned aircraft if omitted
        gs = req.groundspeed_kts
        if gs is None and req.aircraft_id and self._aircraft_registry is not None:
            ac = self._aircraft_registry.get_by_id(req.aircraft_id)
            if ac and ac.position.groundspeed_kts is not None:
                gs = ac.position.groundspeed_kts

        segments: list[RouteSegment] = []
        line_segments: list[list[list[float]]] = []
        total_nm = 0.0

        for a, b in zip(waypoints, waypoints[1:]):
            seg_nm = great_circle_distance_nm(a.latitude, a.longitude, b.latitude, b.longitude)
            seg_init = initial_bearing_deg(a.latitude, a.longitude, b.latitude, b.longitude)
            seg_final = final_bearing_deg(a.latitude, a.longitude, b.latitude, b.longitude)
            seg_dur = calculate_eta_seconds(seg_nm, gs)
            total_nm += seg_nm
            segments.append(
                RouteSegment(
                    from_identifier=a.identifier,
                    to_identifier=b.identifier,
                    distance_nm=round(seg_nm, 2),
                    distance_km=round(nm_to_km(seg_nm), 2),
                    initial_bearing_deg=round(seg_init, 2),
                    final_bearing_deg=round(seg_final, 2),
                    estimated_duration_seconds=seg_dur,
                )
            )
            line_segments.extend(
                interpolate_great_circle(a.latitude, a.longitude, b.latitude, b.longitude, num_points=48)
            )

        route_id = f"rt-{uuid.uuid4().hex[:10]}"
        geometry_geojson = (
            {"type": "LineString", "coordinates": line_segments[0]}
            if len(line_segments) == 1
            else {"type": "MultiLineString", "coordinates": line_segments}
        )

        route = FlightRoute(
            route_id=route_id,
            aircraft_id=req.aircraft_id,
            origin_icao=orig.icao_code or orig.ident,
            destination_icao=dest.icao_code or dest.ident,
            waypoints=waypoints,
            segments=segments,
            total_distance_nm=round(total_nm, 2),
            total_distance_km=round(nm_to_km(total_nm), 2),
            groundspeed_kts=gs,
            estimated_duration_seconds=calculate_eta_seconds(total_nm, gs),
            initial_bearing=segments[0].initial_bearing_deg,
            final_bearing=segments[-1].final_bearing_deg,
            geometry_geojson=geometry_geojson,
            is_geometric_direct_only=True,
            created_at=datetime.now(tz=timezone.utc),
        )

        with self._lock:
            self._routes[route_id] = route
            if req.aircraft_id:
                self._aircraft_routes[req.aircraft_id] = route_id

        return route

    def get_route(self, route_id: str) -> FlightRoute | None:
        with self._lock:
            return self._routes.get(route_id)

    def get_summary(self, route_id: str) -> RouteSummaryResponse | None:
        route = self.get_route(route_id)
        if route is None:
            return None
        return RouteSummaryResponse(
            route_id=route.route_id,
            aircraft_id=route.aircraft_id,
            origin_icao=route.origin_icao,
            destination_icao=route.destination_icao,
            waypoint_count=len(route.waypoints),
            total_distance_nm=route.total_distance_nm,
            total_distance_km=route.total_distance_km,
            initial_bearing=route.initial_bearing,
            final_bearing=route.final_bearing,
            groundspeed_kts=route.groundspeed_kts,
            estimated_duration_seconds=route.estimated_duration_seconds,
            is_geometric_direct_only=route.is_geometric_direct_only,
            created_at=route.created_at,
        )

    def get_aircraft_navigation_status(
        self, aircraft_id: str
    ) -> AircraftNavigationStatusResponse | None:
        if self._aircraft_registry is None:
            return None
        ac = self._aircraft_registry.get_by_id(aircraft_id)
        if ac is None:
            return None

        with self._lock:
            route_id = self._aircraft_routes.get(aircraft_id)
            route = self._routes.get(route_id) if route_id else None

        if route is None:
            return AircraftNavigationStatusResponse(
                aircraft_id=aircraft_id,
                note="No route currently assigned to this aircraft.",
            )

        if ac.position.latitude is None or ac.position.longitude is None:
            return AircraftNavigationStatusResponse(
                aircraft_id=aircraft_id,
                route_id=route.route_id,
                note="Aircraft position unavailable.",
            )

        # Next waypoint defaults to first non-origin waypoint (or destination for direct routes)
        next_wp = route.waypoints[1] if len(route.waypoints) > 1 else route.waypoints[0]
        dest_wp = route.waypoints[-1]

        rem_nm = great_circle_distance_nm(
            ac.position.latitude, ac.position.longitude, dest_wp.latitude, dest_wp.longitude
        )
        brg_next = initial_bearing_deg(
            ac.position.latitude, ac.position.longitude, next_wp.latitude, next_wp.longitude
        )
        eta_s = calculate_eta_seconds(rem_nm, ac.position.groundspeed_kts)

        return AircraftNavigationStatusResponse(
            aircraft_id=aircraft_id,
            route_id=route.route_id,
            distance_remaining_nm=round(rem_nm, 2),
            bearing_to_next_waypoint_deg=round(brg_next, 2),
            next_waypoint_identifier=next_wp.identifier,
            estimated_duration_remaining_seconds=eta_s,
            note="Static snapshot calculation (no aircraft movement active).",
        )
