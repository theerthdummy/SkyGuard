"""Deterministic Phase 10C Flight Plan Validator & Route Builder.

Never fabricates missing aircraft specifications, airport availability, or
published ATC airways.
"""

from typing import Any

from app.aviation.fuel_engine import compute_fuel_consumed
from app.aviation.geo import great_circle_distance_nm, interpolate_great_circle
from app.database.airport_db_repository import AirportDBRepository
from app.fleet.models import FleetAircraft
from app.flight_planner.models import (
    CreateFlightPlanRequest,
    FlightPlanValidationResponse,
    PlannedWaypoint,
    PlanValidationStatus,
    ValidationFinding,
)


def build_route_geometry(
    orig_lat: float,
    orig_lon: float,
    dest_lat: float,
    dest_lon: float,
    waypoints: list[PlannedWaypoint],
) -> tuple[float, dict[str, Any]]:
    chain = [(orig_lat, orig_lon), *[(w.latitude, w.longitude) for w in waypoints], (dest_lat, dest_lon)]
    total_nm = 0.0
    all_segments: list[list[list[float]]] = []
    for i in range(len(chain) - 1):
        lat1, lon1 = chain[i]
        lat2, lon2 = chain[i + 1]
        total_nm += great_circle_distance_nm(lat1, lon1, lat2, lon2)
        all_segments.extend(interpolate_great_circle(lat1, lon1, lat2, lon2))

    if len(all_segments) == 1:
        geojson: dict[str, Any] = {"type": "LineString", "coordinates": all_segments[0]}
    else:
        geojson = {"type": "MultiLineString", "coordinates": all_segments}
    return round(total_nm, 2), geojson


def validate_flight_plan(
    req: CreateFlightPlanRequest,
    aircraft: FleetAircraft | None,
    airport_repo: AirportDBRepository,
) -> tuple[FlightPlanValidationResponse, float | None, dict[str, Any] | None]:
    findings: list[ValidationFinding] = []
    has_invalid = False
    has_insufficient = False
    has_warning = False

    # 1. Aircraft check
    if aircraft is None:
        has_invalid = True
        findings.append(
            ValidationFinding(
                category="AIRCRAFT",
                severity="ERROR",
                status=PlanValidationStatus.INVALID,
                explanation=f"Aircraft '{req.aircraft_id}' not found in Fleet Manager.",
                source="fleet_manager",
            )
        )

    # 2. Airport checks
    dep_detail = airport_repo.get_airport_detail(req.departure_icao)
    dest_detail = airport_repo.get_airport_detail(req.destination_icao)
    if dep_detail is None:
        has_invalid = True
        findings.append(
            ValidationFinding(
                category="AIRPORT",
                severity="ERROR",
                status=PlanValidationStatus.INVALID,
                explanation=f"Departure airport '{req.departure_icao.upper()}' not found in OurAirports DB.",
                source="ourairports",
            )
        )
    if dest_detail is None:
        has_invalid = True
        findings.append(
            ValidationFinding(
                category="AIRPORT",
                severity="ERROR",
                status=PlanValidationStatus.INVALID,
                explanation=f"Destination airport '{req.destination_icao.upper()}' not found in OurAirports DB.",
                source="ourairports",
            )
        )

    # 3. Runway existence checks (operational status remains UNKNOWN)
    for label, rwy_sel, detail in [
        ("departure", req.departure_runway, dep_detail),
        ("destination", req.destination_runway, dest_detail),
    ]:
        if rwy_sel and detail is not None:
            valid_desigs = set()
            for r in detail.runways:
                if r.low_end_ident:
                    valid_desigs.add(r.low_end_ident.upper())
                if r.high_end_ident:
                    valid_desigs.add(r.high_end_ident.upper())
                if r.low_end_ident and r.high_end_ident:
                    valid_desigs.add(f"{r.low_end_ident}/{r.high_end_ident}".upper())
            if rwy_sel.strip().upper() not in valid_desigs:
                has_invalid = True
                findings.append(
                    ValidationFinding(
                        category="RUNWAY",
                        severity="ERROR",
                        status=PlanValidationStatus.INVALID,
                        explanation=f"Selected {label} runway '{rwy_sel}' not found at {detail.airport.ident}.",
                        source="ourairports",
                    )
                )
            else:
                has_warning = True
                findings.append(
                    ValidationFinding(
                        category="RUNWAY",
                        severity="INFO",
                        status=PlanValidationStatus.WARNING,
                        explanation=(
                            f"Selected {label} runway '{rwy_sel}' exists in OurAirports reference data. "
                            "Live NOTAM/closure status is UNKNOWN."
                        ),
                        source="ourairports",
                        missing_information=["live_notams", "runway_operational_status"],
                    )
                )

    # 4. Route calculation
    total_nm: float | None = None
    geojson: dict[str, Any] | None = None
    if dep_detail is not None and dest_detail is not None:
        total_nm, geojson = build_route_geometry(
            dep_detail.airport.latitude,
            dep_detail.airport.longitude,
            dest_detail.airport.latitude,
            dest_detail.airport.longitude,
            req.waypoints,
        )
        findings.append(
            ValidationFinding(
                category="ROUTE",
                severity="INFO",
                status=PlanValidationStatus.VALID,
                explanation=(
                    f"Direct great-circle route computed ({total_nm} NM across {len(req.waypoints)} intermediate waypoint(s)). "
                    "Not a published ATC airway route."
                ),
                evidence={"total_distance_nm": total_nm, "waypoints": len(req.waypoints)},
                source="navigation_engine",
            )
        )

    # 5. Performance / Altitude / Speed checks
    est_dur_s: float | None = None
    est_fuel_req: float | None = None
    est_fuel_rem: float | None = None

    if aircraft is not None:
        ch = aircraft.characteristics
        pf = aircraft.performance
        speed = req.cruise_speed_kts or ch.cruise_speed_kts
        alt = req.cruise_altitude_ft
        if alt is not None and ch.service_ceiling_ft is not None and alt > ch.service_ceiling_ft:
            has_invalid = True
            findings.append(
                ValidationFinding(
                    category="PERFORMANCE",
                    severity="ERROR",
                    status=PlanValidationStatus.INVALID,
                    explanation=f"Cruise altitude {int(alt)} ft exceeds configured ceiling {int(ch.service_ceiling_ft)} ft.",
                    source="fleet_manager",
                )
            )
        if (
            req.cruise_speed_kts is not None
            and ch.max_operating_speed_kts is not None
            and req.cruise_speed_kts > ch.max_operating_speed_kts
        ):
            has_invalid = True
            findings.append(
                ValidationFinding(
                    category="PERFORMANCE",
                    severity="ERROR",
                    status=PlanValidationStatus.INVALID,
                    explanation=f"Cruise speed {req.cruise_speed_kts} kt exceeds max speed {ch.max_operating_speed_kts} kt.",
                    source="fleet_manager",
                )
            )
        if (
            req.initial_fuel_kg is not None
            and ch.max_fuel_capacity_kg is not None
            and req.initial_fuel_kg > ch.max_fuel_capacity_kg
        ):
            has_invalid = True
            findings.append(
                ValidationFinding(
                    category="FUEL",
                    severity="ERROR",
                    status=PlanValidationStatus.INVALID,
                    explanation=f"Initial fuel {req.initial_fuel_kg} kg exceeds max capacity {ch.max_fuel_capacity_kg} kg.",
                    source="fleet_manager",
                )
            )

        if total_nm is not None and speed and speed > 0:
            est_dur_s = round((total_nm / speed) * 3600.0, 1)
            if pf.fuel_flow_cruise_kg_per_hour is not None:
                est_fuel_req = round(
                    compute_fuel_consumed(pf.fuel_flow_cruise_kg_per_hour, est_dur_s) or 0.0, 1
                )
                if req.initial_fuel_kg is not None:
                    est_fuel_rem = round(req.initial_fuel_kg - est_fuel_req, 1)
                    if est_fuel_rem < 0:
                        has_warning = True
                        findings.append(
                            ValidationFinding(
                                category="FUEL",
                                severity="WARNING",
                                status=PlanValidationStatus.WARNING,
                                explanation=(
                                    f"Estimated fuel deficit: requires ~{est_fuel_req} kg vs {req.initial_fuel_kg} kg loaded."
                                ),
                                source="fuel_engine",
                            )
                        )
            else:
                has_insufficient = True
                findings.append(
                    ValidationFinding(
                        category="FUEL",
                        severity="INFO",
                        status=PlanValidationStatus.INSUFFICIENT_DATA,
                        explanation="Cruise fuel flow is UNKNOWN — fuel requirement cannot be calculated.",
                        source="fleet_manager",
                        missing_information=["fuel_flow_cruise_kg_per_hour"],
                    )
                )
        else:
            has_insufficient = True
            findings.append(
                ValidationFinding(
                    category="PERFORMANCE",
                    severity="INFO",
                    status=PlanValidationStatus.INSUFFICIENT_DATA,
                    explanation="Cruise speed is UNKNOWN — duration and fuel estimates unavailable.",
                    source="fleet_manager",
                    missing_information=["cruise_speed_kts"],
                )
            )

    if has_invalid:
        overall = PlanValidationStatus.INVALID
    elif has_insufficient:
        overall = PlanValidationStatus.INSUFFICIENT_DATA
    elif has_warning:
        overall = PlanValidationStatus.WARNING
    else:
        overall = PlanValidationStatus.VALID

    return (
        FlightPlanValidationResponse(
            status=overall,
            total_distance_nm=total_nm,
            estimated_duration_seconds=est_dur_s,
            estimated_fuel_required_kg=est_fuel_req,
            estimated_fuel_remaining_kg=est_fuel_rem,
            findings=findings,
        ),
        total_nm,
        geojson,
    )
