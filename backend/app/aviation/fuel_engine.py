"""Reusable Phase 1D fuel & aircraft performance calculations."""

import threading
from datetime import datetime, timezone

from app.models.aircraft import AircraftSource, AircraftState
from app.models.performance import (
    AircraftPerformanceConfig,
    FuelCalculationRequest,
    FuelCalculationResponse,
    FuelDataSource,
    FuelStateModel,
    FuelStatus,
    PerformanceListResponse,
)

# Clearly labeled illustrative configuration — NOT manufacturer data.
DEFAULT_ILLUSTRATIVE_CONFIG = AircraftPerformanceConfig(
    aircraft_type="NARROWBODY_ILLUSTRATIVE",
    manufacturer=None,
    model="Illustrative Single-Aisle Twin",
    fuel_capacity_kg=19000.0,
    maximum_takeoff_weight_kg=None,
    maximum_landing_weight_kg=None,
    cruise_speed_kts=450.0,
    maximum_speed_kts=470.0,
    typical_cruise_altitude_ft=35000.0,
    climb_rate_fpm=2000.0,
    descent_rate_fpm=1800.0,
    fuel_flow_climb_kg_per_hour=3600.0,
    fuel_flow_cruise_kg_per_hour=2400.0,
    fuel_flow_descent_kg_per_hour=1200.0,
    source="skyguard_illustrative",
    configuration_type="SIMULATED",
    notes=(
        "Illustrative configuration for educational prototyping only. "
        "Not authoritative manufacturer performance data."
    ),
)


class DuplicatePerformanceTypeError(ValueError):
    """Raised when attempting to register an existing aircraft_type."""


class PerformanceRegistry:
    """Thread-safe registry for aircraft performance configurations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._configs: dict[str, AircraftPerformanceConfig] = {}
        self.register(DEFAULT_ILLUSTRATIVE_CONFIG)

    def register(self, cfg: AircraftPerformanceConfig) -> AircraftPerformanceConfig:
        key = cfg.aircraft_type.strip().upper()
        with self._lock:
            if key in self._configs:
                raise DuplicatePerformanceTypeError(
                    f"Aircraft performance type '{key}' already exists."
                )
            normalized = cfg.model_copy(update={"aircraft_type": key})
            self._configs[key] = normalized
            return normalized

    def get(self, aircraft_type: str | None) -> AircraftPerformanceConfig | None:
        if not aircraft_type:
            return None
        with self._lock:
            return self._configs.get(aircraft_type.strip().upper())

    def list_all(self) -> PerformanceListResponse:
        with self._lock:
            items = list(self._configs.values())
        return PerformanceListResponse(items=items, total=len(items))


def compute_fuel_percentage(
    remaining_kg: float | None, capacity_kg: float | None
) -> float | None:
    if remaining_kg is None or capacity_kg is None or capacity_kg <= 0:
        return None
    if remaining_kg < 0:
        raise ValueError("fuel_remaining_kg cannot be negative.")
    if remaining_kg > capacity_kg:
        raise ValueError("fuel_remaining_kg cannot exceed fuel_capacity_kg.")
    return round((remaining_kg / capacity_kg) * 100.0, 1)


def compute_fuel_consumed(
    fuel_flow_kg_per_hour: float | None, elapsed_seconds: float | None
) -> float | None:
    if fuel_flow_kg_per_hour is None or elapsed_seconds is None:
        return None
    if fuel_flow_kg_per_hour < 0 or elapsed_seconds < 0:
        raise ValueError("Fuel flow and elapsed seconds must be nonnegative.")
    return round(fuel_flow_kg_per_hour * (elapsed_seconds / 3600.0), 2)


def compute_endurance_seconds(
    remaining_kg: float | None, fuel_flow_kg_per_hour: float | None
) -> float | None:
    if remaining_kg is None or fuel_flow_kg_per_hour is None:
        return None
    if fuel_flow_kg_per_hour <= 0 or remaining_kg < 0:
        return None
    return round((remaining_kg / fuel_flow_kg_per_hour) * 3600.0, 1)


def compute_range_nm(
    endurance_seconds: float | None, groundspeed_kts: float | None
) -> float | None:
    if endurance_seconds is None or groundspeed_kts is None or groundspeed_kts <= 0:
        return None
    return round((endurance_seconds / 3600.0) * groundspeed_kts, 1)


def classify_fuel_status(
    fuel_percentage: float | None, endurance_seconds: float | None
) -> FuelStatus:
    if fuel_percentage is None and endurance_seconds is None:
        return FuelStatus.UNKNOWN
    end_min = endurance_seconds / 60.0 if endurance_seconds is not None else None
    if (end_min is not None and end_min < 30) or (
        fuel_percentage is not None and fuel_percentage < 10
    ):
        return FuelStatus.CRITICAL
    if (end_min is not None and end_min < 60) or (
        fuel_percentage is not None and fuel_percentage < 20
    ):
        return FuelStatus.LOW
    if (end_min is not None and end_min < 120) or (
        fuel_percentage is not None and fuel_percentage < 35
    ):
        return FuelStatus.CAUTION
    return FuelStatus.NOMINAL


def build_fuel_state(
    aircraft: AircraftState, perf_registry: PerformanceRegistry
) -> FuelStateModel:
    """Build a FuelStateModel without fabricating fuel for REAL aircraft."""
    if aircraft.source == AircraftSource.REAL and aircraft.fuel.fuel_remaining_kg is None:
        return FuelStateModel(
            aircraft_id=aircraft.identity.aircraft_id,
            fuel_status=FuelStatus.UNKNOWN,
            data_source=FuelDataSource.UNAVAILABLE,
            timestamp=datetime.now(tz=timezone.utc),
        )

    cfg = perf_registry.get(aircraft.identity.aircraft_type)
    capacity = aircraft.fuel.fuel_capacity_kg or (cfg.fuel_capacity_kg if cfg else None)
    remaining = aircraft.fuel.fuel_remaining_kg
    flow = aircraft.fuel.fuel_flow_kg_per_hour or (
        cfg.fuel_flow_cruise_kg_per_hour if cfg and aircraft.source == AircraftSource.SIMULATED else None
    )

    pct = compute_fuel_percentage(remaining, capacity)
    endurance = compute_endurance_seconds(remaining, flow)
    range_nm = compute_range_nm(endurance, aircraft.position.groundspeed_kts)
    status = classify_fuel_status(pct, endurance)

    source = (
        FuelDataSource.SIMULATED
        if aircraft.source == AircraftSource.SIMULATED
        else FuelDataSource.MEASURED
    )

    return FuelStateModel(
        aircraft_id=aircraft.identity.aircraft_id,
        fuel_capacity_kg=capacity,
        fuel_remaining_kg=remaining,
        fuel_flow_kg_per_hour=flow,
        fuel_percentage=pct,
        estimated_endurance_seconds=endurance,
        estimated_range_nm=range_nm,
        fuel_status=status,
        data_source=source,
        timestamp=datetime.now(tz=timezone.utc),
    )


def calculate_route_fuel(
    aircraft: AircraftState,
    req: FuelCalculationRequest,
    perf_registry: PerformanceRegistry,
    resolved_distance_nm: float | None = None,
) -> FuelCalculationResponse:
    """Compute estimated trip fuel, reserve fuel, and destination fuel margin."""
    cfg = perf_registry.get(aircraft.identity.aircraft_type)
    dist = req.distance_nm if req.distance_nm is not None else resolved_distance_nm
    gs = req.groundspeed_kts or aircraft.position.groundspeed_kts
    flow = req.fuel_flow_kg_per_hour or aircraft.fuel.fuel_flow_kg_per_hour or (
        cfg.fuel_flow_cruise_kg_per_hour if cfg and aircraft.source == AircraftSource.SIMULATED else None
    )
    remaining = aircraft.fuel.fuel_remaining_kg

    duration_s = (
        round((dist / gs) * 3600.0, 1)
        if dist is not None and gs is not None and gs > 0
        else None
    )
    trip_fuel = compute_fuel_consumed(flow, duration_s)
    elapsed_fuel = compute_fuel_consumed(flow, req.elapsed_seconds)
    reserve_fuel = (
        round(flow * (req.reserve_minutes / 60.0), 2)
        if flow is not None and flow >= 0
        else None
    )

    rem_dest = (
        round(remaining - trip_fuel, 2)
        if remaining is not None and trip_fuel is not None
        else None
    )
    sufficient = (
        rem_dest >= reserve_fuel
        if rem_dest is not None and reserve_fuel is not None
        else None
    )

    endurance = compute_endurance_seconds(remaining, flow)
    capacity = aircraft.fuel.fuel_capacity_kg or (cfg.fuel_capacity_kg if cfg else None)
    pct = compute_fuel_percentage(remaining, capacity)
    status = classify_fuel_status(pct, endurance)

    source = (
        FuelDataSource.UNAVAILABLE
        if aircraft.source == AircraftSource.REAL and remaining is None
        else FuelDataSource.ESTIMATED
    )

    return FuelCalculationResponse(
        aircraft_id=aircraft.identity.aircraft_id,
        distance_nm=dist,
        groundspeed_kts=gs,
        fuel_flow_kg_per_hour=flow,
        estimated_duration_seconds=duration_s,
        estimated_trip_fuel_kg=trip_fuel,
        estimated_fuel_consumed_elapsed_kg=elapsed_fuel,
        reserve_fuel_kg=reserve_fuel,
        estimated_fuel_remaining_at_destination_kg=rem_dest,
        sufficient_estimated_fuel=sufficient,
        fuel_status=status,
        data_source=source,
        timestamp=datetime.now(tz=timezone.utc),
    )
