"""Deterministic Phase 1E flight simulation engine.

Independent of HTTP endpoints and React components. Uses lazy monotonic-clock
advancement when running so there are zero stray background threads, while
also supporting explicit `step(dt_seconds)` calls in unit tests.
"""

import threading
import time
import uuid
from datetime import datetime, timezone

from app.aviation.fuel_engine import (
    compute_endurance_seconds,
    compute_fuel_consumed,
    compute_fuel_percentage,
)
from app.aviation.geo import (
    destination_point,
    great_circle_distance_nm,
    initial_bearing_deg,
    interpolate_great_circle,
    nm_to_km,
)
from app.aviation.navigation_engine import NavigationEngine
from app.models.navigation import (
    CreateRouteRequest,
    FlightRoute,
    RouteSegment,
    Waypoint,
    WaypointType,
)
from app.models.simulation import (
    CreateSimulationRequest,
    EventSeverity,
    SimFlightPhase,
    SimulatedAircraftState,
    SimulationAircraftConfig,
    SimulationEvent,
    SimulationListResponse,
    SimulationState,
    SimulationStatus,
)


def _compute_phase(progress_pct: float, arrived: bool) -> SimFlightPhase:
    """Configurable deterministic phase mapping by route progress percentage."""
    if arrived or progress_pct >= 100.0:
        return SimFlightPhase.ARRIVED
    if progress_pct <= 0.0:
        return SimFlightPhase.PARKED
    if progress_pct < 2.0:
        return SimFlightPhase.TAXI
    if progress_pct < 5.0:
        return SimFlightPhase.TAKEOFF
    if progress_pct < 15.0:
        return SimFlightPhase.CLIMB
    if progress_pct < 80.0:
        return SimFlightPhase.CRUISE
    if progress_pct < 92.0:
        return SimFlightPhase.DESCENT
    if progress_pct < 98.0:
        return SimFlightPhase.APPROACH
    return SimFlightPhase.LANDING


def _compute_profile_altitude(phase: SimFlightPhase, progress_pct: float, cruise_alt: float) -> float:
    if phase in (SimFlightPhase.PARKED, SimFlightPhase.TAXI, SimFlightPhase.ARRIVED):
        return 0.0
    if phase == SimFlightPhase.TAKEOFF:
        return round(cruise_alt * 0.1 * ((progress_pct - 2.0) / 3.0), 0)
    if phase == SimFlightPhase.CLIMB:
        return round(cruise_alt * (0.1 + 0.9 * ((progress_pct - 5.0) / 10.0)), 0)
    if phase == SimFlightPhase.CRUISE:
        return cruise_alt
    if phase == SimFlightPhase.DESCENT:
        return round(cruise_alt * (1.0 - 0.7 * ((progress_pct - 80.0) / 12.0)), 0)
    if phase == SimFlightPhase.APPROACH:
        return round(cruise_alt * (0.3 - 0.25 * ((progress_pct - 92.0) / 6.0)), 0)
    # LANDING
    return round(cruise_alt * 0.05 * max(0.0, 1.0 - (progress_pct - 98.0) / 2.0), 0)


class SimulationInstance:
    """Isolated deterministic simulation holding one or more aircraft."""

    def __init__(
        self,
        simulation_id: str,
        name: str,
        configs: list[SimulationAircraftConfig],
        routes: dict[str, FlightRoute],
        speed_multiplier: float = 10.0,
        on_record_track=None,
    ) -> None:
        self.simulation_id = simulation_id
        self.run_id = f"run-{uuid.uuid4().hex[:8]}"
        self.name = name
        # Immutable original scheduled configuration & routes (NEVER mutated by diversion)
        self._original_configs = {c.aircraft_id: c.model_copy(deep=True) for c in configs}
        self._original_routes = {aid: r.model_copy(deep=True) for aid, r in routes.items()}
        self._configs = {c.aircraft_id: c.model_copy(deep=True) for c in configs}
        self._routes = {aid: r.model_copy(deep=True) for aid, r in routes.items()}
        self.speed_multiplier = speed_multiplier
        self._on_record_track = on_record_track
        self.status = SimulationStatus.CREATED
        self.sim_elapsed_seconds = 0.0
        self.created_at = datetime.now(tz=timezone.utc)
        self.updated_at = self.created_at
        self._last_wall_time: float | None = None
        self.events: list[SimulationEvent] = []
        self.aircraft: dict[str, SimulatedAircraftState] = {}
        self._init_aircraft()

    def _emit(
        self,
        event_type: str,
        message: str,
        severity: EventSeverity = EventSeverity.INFO,
        aircraft_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        self.events.append(
            SimulationEvent(
                event_id=f"ev-{uuid.uuid4().hex[:10]}",
                simulation_id=self.simulation_id,
                aircraft_id=aircraft_id,
                event_type=event_type,
                severity=severity,
                message=message,
                timestamp=datetime.now(tz=timezone.utc),
                metadata=metadata or {},
            )
        )

    def _init_aircraft(self) -> None:
        self.aircraft.clear()
        for aid, cfg in self._configs.items():
            if cfg.fuel_remaining_kg > cfg.fuel_capacity_kg:
                raise ValueError(
                    f"Aircraft '{aid}': fuel_remaining_kg cannot exceed fuel_capacity_kg."
                )
            route = self._routes[aid]
            origin = route.waypoints[0]
            pct = compute_fuel_percentage(cfg.fuel_remaining_kg, cfg.fuel_capacity_kg) or 0.0
            endurance = compute_endurance_seconds(
                cfg.fuel_remaining_kg, cfg.fuel_flow_kg_per_hour
            )
            self.aircraft[aid] = SimulatedAircraftState(
                aircraft_id=aid,
                callsign=cfg.callsign,
                route_id=route.route_id,
                origin_icao=route.origin_icao,
                destination_icao=route.destination_icao,
                latitude=origin.latitude,
                longitude=origin.longitude,
                altitude_ft=0.0,
                groundspeed_kts=0.0,
                heading_deg=route.initial_bearing,
                vertical_rate_fpm=0.0,
                flight_phase=SimFlightPhase.PARKED,
                current_waypoint_index=0,
                total_waypoints=len(route.waypoints),
                distance_traveled_nm=0.0,
                distance_remaining_nm=route.total_distance_nm,
                total_distance_nm=route.total_distance_nm,
                progress_pct=0.0,
                fuel_capacity_kg=cfg.fuel_capacity_kg,
                fuel_remaining_kg=cfg.fuel_remaining_kg,
                fuel_flow_kg_per_hour=cfg.fuel_flow_kg_per_hour,
                fuel_percentage=pct,
                estimated_endurance_seconds=endurance,
                route_geojson=route.geometry_geojson,
            )

    def start(self) -> None:
        if self.status in (SimulationStatus.COMPLETED, SimulationStatus.FUEL_EXHAUSTED):
            return
        self.status = SimulationStatus.RUNNING
        self._last_wall_time = time.monotonic()
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit("SIMULATION_STARTED", f"Simulation '{self.name}' started.")
        if self._on_record_track:
            self._on_record_track(self.simulation_id, list(self.aircraft.values()), True)

    def pause(self) -> None:
        self.sync_clock()
        if self.status != SimulationStatus.RUNNING:
            return
        self.status = SimulationStatus.PAUSED
        self._last_wall_time = None
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit("SIMULATION_PAUSED", f"Simulation '{self.name}' paused.")
        if self._on_record_track:
            self._on_record_track(self.simulation_id, list(self.aircraft.values()), True)

    def resume(self) -> None:
        if self.status != SimulationStatus.PAUSED:
            return
        self.status = SimulationStatus.RUNNING
        self._last_wall_time = time.monotonic()
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit("SIMULATION_RESUMED", f"Simulation '{self.name}' resumed.")

    def stop(self) -> None:
        self.sync_clock()
        self.status = SimulationStatus.STOPPED
        self._last_wall_time = None
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit("SIMULATION_STOPPED", f"Simulation '{self.name}' stopped.")
        if self._on_record_track:
            self._on_record_track(self.simulation_id, list(self.aircraft.values()), True)

    def reset(self) -> None:
        self.status = SimulationStatus.CREATED
        self.run_id = f"run-{uuid.uuid4().hex[:8]}"
        self.sim_elapsed_seconds = 0.0
        self._last_wall_time = None
        self.events.clear()
        # Restore immutable original scheduled configs & routes (never keep diverted dest!)
        self._configs = {
            aid: cfg.model_copy(deep=True) for aid, cfg in self._original_configs.items()
        }
        self._routes = {
            aid: route.model_copy(deep=True) for aid, route in self._original_routes.items()
        }
        self._init_aircraft()
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit(
            "SIMULATION_RESET",
            f"Simulation '{self.name}' reset to original scheduled route (run {self.run_id}).",
            metadata={"run_id": self.run_id},
        )

    def inject_failure(
        self,
        aircraft_id: str,
        failure_type: str,
        *,
        severity: str = "HIGH",
        policy: str = "TAKEOFF_PROHIBITING",
        description: str | None = None,
    ) -> SimulatedAircraftState | None:
        """Inject a controlled simulated failure respecting ground/takeoff policy."""
        self.sync_clock()
        ac = self.aircraft.get(aircraft_id)
        if ac is None:
            return None
        failure = {
            "failure_id": f"fail-{uuid.uuid4().hex[:8]}",
            "failure_type": failure_type.upper(),
            "severity": severity.upper(),
            "policy": policy.upper(),  # GROUND_ONLY, TAKEOFF_PROHIBITING, DEGRADED_AIRBORNE
            "description": description or f"Simulated {failure_type.upper()} ({policy.upper()}).",
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "run_id": self.run_id,
        }
        ac.active_failures.append(failure)
        if (
            policy.upper() == "TAKEOFF_PROHIBITING"
            and ac.flight_phase in (SimFlightPhase.PARKED, SimFlightPhase.TAXI)
        ):
            ac.grounded_by_failure = True
            ac.groundspeed_kts = 0.0
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit(
            "FAILURE_INJECTED",
            f"{ac.callsign}: {failure['description']}",
            severity=EventSeverity.CRITICAL if severity.upper() == "CRITICAL" else EventSeverity.WARNING,
            aircraft_id=aircraft_id,
            metadata=failure,
        )
        return ac

    def clear_failures(self, aircraft_id: str) -> SimulatedAircraftState | None:
        ac = self.aircraft.get(aircraft_id)
        if ac is None:
            return None
        ac.active_failures.clear()
        ac.grounded_by_failure = False
        self.updated_at = datetime.now(tz=timezone.utc)
        self._emit(
            "FAILURES_CLEARED",
            f"{ac.callsign}: active simulated failures cleared.",
            aircraft_id=aircraft_id,
        )
        return ac

    def set_speed(self, speed_multiplier: float) -> None:
        self.sync_clock()
        self.speed_multiplier = speed_multiplier
        self.updated_at = datetime.now(tz=timezone.utc)

    def divert_aircraft(
        self,
        aircraft_id: str,
        destination_ident: str,
        airport_repo,
        reason: str | None = None,
    ) -> SimulatedAircraftState | None:
        """Dynamically divert a simulated aircraft from its current position to a new airport."""
        self.sync_clock()
        ac = self.aircraft.get(aircraft_id)
        if ac is None:
            return None

        dest_detail = airport_repo.get_airport_detail(destination_ident)
        if dest_detail is None:
            return None

        dest = dest_detail.airport
        dest_code = dest.icao_code or dest.ident
        old_dest = ac.destination_icao

        dist_nm = great_circle_distance_nm(
            ac.latitude, ac.longitude, dest.latitude, dest.longitude
        )
        brg = initial_bearing_deg(
            ac.latitude, ac.longitude, dest.latitude, dest.longitude
        )
        segments = interpolate_great_circle(
            ac.latitude, ac.longitude, dest.latitude, dest.longitude
        )
        geojson = (
            {"type": "LineString", "coordinates": segments[0]}
            if len(segments) == 1
            else {"type": "MultiLineString", "coordinates": segments}
        )

        wp_cur = Waypoint(
            waypoint_id=f"wp-div-0-{ac.aircraft_id}",
            identifier="DIVERT",
            latitude=ac.latitude,
            longitude=ac.longitude,
            altitude_constraint_ft=ac.altitude_ft,
            waypoint_type=WaypointType.USER_DEFINED,
            sequence_number=0,
        )
        wp_dest = Waypoint(
            waypoint_id=f"wp-div-1-{dest.ident}",
            identifier=dest_code,
            latitude=dest.latitude,
            longitude=dest.longitude,
            altitude_constraint_ft=dest.elevation_ft,
            waypoint_type=WaypointType.AIRPORT,
            sequence_number=1,
        )
        new_route = FlightRoute(
            route_id=f"div-{uuid.uuid4().hex[:8]}",
            aircraft_id=ac.aircraft_id,
            origin_icao=ac.origin_icao,
            destination_icao=dest_code,
            waypoints=[wp_cur, wp_dest],
            segments=[
                RouteSegment(
                    from_identifier="DIVERT",
                    to_identifier=dest_code,
                    distance_nm=round(dist_nm, 2),
                    distance_km=round(nm_to_km(dist_nm), 2),
                    initial_bearing_deg=round(brg, 1),
                    final_bearing_deg=round(brg, 1),
                )
            ],
            total_distance_nm=round(dist_nm, 2),
            total_distance_km=round(nm_to_km(dist_nm), 2),
            initial_bearing=round(brg, 1),
            final_bearing=round(brg, 1),
            geometry_geojson=geojson,
        )
        self._routes[aircraft_id] = new_route

        ac.route_id = new_route.route_id
        ac.destination_icao = dest_code
        ac.heading_deg = round(brg, 1)
        ac.current_waypoint_index = 0
        ac.total_waypoints = 2
        ac.distance_traveled_nm = 0.0
        ac.distance_remaining_nm = round(dist_nm, 2)
        ac.total_distance_nm = max(round(dist_nm, 2), 0.1)
        ac.progress_pct = 0.0
        ac.arrived = False
        ac.route_geojson = geojson

        self.updated_at = datetime.now(tz=timezone.utc)
        msg = f"{ac.callsign} diverted {old_dest} -> {dest_code} ({round(dist_nm, 1)} NM)."
        if reason:
            msg = f"{msg} Reason: {reason}"
        self._emit(
            "ROUTE_DIVERTED",
            msg,
            severity=EventSeverity.WARNING,
            aircraft_id=aircraft_id,
            metadata={"old_destination": old_dest, "new_destination": dest_code, "distance_nm": round(dist_nm, 1)},
        )
        if self._on_record_track:
            self._on_record_track(self.simulation_id, list(self.aircraft.values()), True)
        return ac

    def sync_clock(self) -> None:
        if self.status != SimulationStatus.RUNNING or self._last_wall_time is None:
            return
        now = time.monotonic()
        dt_real = max(0.0, now - self._last_wall_time)
        self._last_wall_time = now
        if dt_real > 0:
            self.step(dt_real * self.speed_multiplier)

    def step(self, dt_sim_seconds: float) -> None:
        """Advance all active aircraft deterministically by dt_sim_seconds."""
        if dt_sim_seconds <= 0:
            return
        if self.status not in (SimulationStatus.RUNNING, SimulationStatus.CREATED):
            return

        self.sim_elapsed_seconds += dt_sim_seconds
        all_done = True
        any_exhausted = False

        for aid, ac in self.aircraft.items():
            if ac.arrived or ac.fuel_exhausted or ac.grounded_by_failure:
                continue

            all_done = False
            cfg = self._configs[aid]
            route = self._routes[aid]

            # 1. Fuel consumption (never negative; applies real FUEL_LEAK multiplier!)
            burn_mult = 1.0
            speed_mult = 1.0
            alt_cap: float | None = None
            for fl in ac.active_failures:
                fid = fl.get("failure_type") or ""
                if fid == "FUEL_LEAK_AIRBORNE":
                    burn_mult = max(burn_mult, 2.5)
                elif fid == "ENGINE_PERF_DEGRADATION":
                    speed_mult = min(speed_mult, 0.78)
                elif fid == "CABIN_PRESSURIZATION_LOSS":
                    alt_cap = 10000.0 if alt_cap is None else min(alt_cap, 10000.0)

            burn = compute_fuel_consumed(cfg.fuel_flow_kg_per_hour * burn_mult, dt_sim_seconds) or 0.0
            new_fuel = max(0.0, ac.fuel_remaining_kg - burn)
            ac.fuel_remaining_kg = round(new_fuel, 2)
            ac.fuel_percentage = compute_fuel_percentage(new_fuel, ac.fuel_capacity_kg) or 0.0
            ac.estimated_endurance_seconds = compute_endurance_seconds(
                new_fuel, ac.fuel_flow_kg_per_hour
            )

            if not ac.low_fuel_alerted and ac.fuel_percentage < 20.0:
                ac.low_fuel_alerted = True
                self._emit(
                    "LOW_FUEL",
                    f"{ac.callsign} low fuel ({ac.fuel_percentage}% remaining).",
                    severity=EventSeverity.WARNING,
                    aircraft_id=aid,
                )

            if new_fuel <= 0.0:
                ac.fuel_exhausted = True
                ac.groundspeed_kts = 0.0
                any_exhausted = True
                self._emit(
                    "FUEL_EXHAUSTED",
                    f"{ac.callsign} exhausted simulated fuel.",
                    severity=EventSeverity.CRITICAL,
                    aircraft_id=aid,
                )
                continue

            # 2. Movement along great-circle route (applies real speed_factor!)
            eff_speed_kts = cfg.cruise_speed_kts * speed_mult
            step_nm = eff_speed_kts * (dt_sim_seconds / 3600.0)
            target_idx = min(ac.current_waypoint_index + 1, len(route.waypoints) - 1)
            target_wp = route.waypoints[target_idx]

            dist_to_target = great_circle_distance_nm(
                ac.latitude, ac.longitude, target_wp.latitude, target_wp.longitude
            )
            brg = initial_bearing_deg(
                ac.latitude, ac.longitude, target_wp.latitude, target_wp.longitude
            )

            if step_nm >= dist_to_target:
                ac.latitude = target_wp.latitude
                ac.longitude = target_wp.longitude
                ac.distance_traveled_nm = round(ac.distance_traveled_nm + dist_to_target, 2)
                ac.current_waypoint_index = target_idx
                if target_idx == len(route.waypoints) - 1:
                    ac.arrived = True
                    ac.groundspeed_kts = 0.0
                    ac.distance_remaining_nm = 0.0
                    ac.progress_pct = 100.0
                    self._emit(
                        "DESTINATION_REACHED",
                        f"{ac.callsign} arrived at {target_wp.identifier}.",
                        aircraft_id=aid,
                    )
                else:
                    self._emit(
                        "WAYPOINT_REACHED",
                        f"{ac.callsign} reached waypoint {target_wp.identifier}.",
                        aircraft_id=aid,
                    )
            else:
                new_lat, new_lon = destination_point(ac.latitude, ac.longitude, brg, step_nm)
                ac.latitude = round(new_lat, 6)
                ac.longitude = round(new_lon, 6)
                ac.heading_deg = round(brg, 1)
                ac.groundspeed_kts = round(eff_speed_kts, 1)
                ac.distance_traveled_nm = round(ac.distance_traveled_nm + step_nm, 2)

            if not ac.arrived:
                dest_wp = route.waypoints[-1]
                ac.distance_remaining_nm = round(
                    great_circle_distance_nm(
                        ac.latitude, ac.longitude, dest_wp.latitude, dest_wp.longitude
                    ),
                    2,
                )
                ac.progress_pct = (
                    round(min(99.9, (ac.distance_traveled_nm / max(ac.total_distance_nm, 0.1)) * 100.0), 1)
                )

            # 3. Flight phase transitions & profile altitude
            prev_phase = ac.flight_phase
            next_phase = _compute_phase(ac.progress_pct, ac.arrived)
            ac.flight_phase = next_phase
            ac.altitude_ft = _compute_profile_altitude(
                next_phase, ac.progress_pct, cfg.cruise_altitude_ft
            )
            if alt_cap is not None and ac.altitude_ft > alt_cap:
                ac.altitude_ft = alt_cap
            if next_phase != prev_phase:
                self._emit(
                    "PHASE_CHANGED",
                    f"{ac.callsign} transitioned {prev_phase.value} -> {next_phase.value}.",
                    aircraft_id=aid,
                )

        if any_exhausted:
            self.status = SimulationStatus.FUEL_EXHAUSTED
            self._last_wall_time = None
        elif len(self.aircraft) > 0 and all(
            a.arrived or a.fuel_exhausted for a in self.aircraft.values()
        ):
            self.status = SimulationStatus.COMPLETED
            self._last_wall_time = None

        self.updated_at = datetime.now(tz=timezone.utc)
        if self._on_record_track:
            force = self.status in (SimulationStatus.COMPLETED, SimulationStatus.FUEL_EXHAUSTED)
            self._on_record_track(self.simulation_id, list(self.aircraft.values()), force)

    def snapshot(self) -> SimulationState:
        self.sync_clock()
        return SimulationState(
            simulation_id=self.simulation_id,
            run_id=self.run_id,
            name=self.name,
            status=self.status,
            speed_multiplier=self.speed_multiplier,
            sim_elapsed_seconds=round(self.sim_elapsed_seconds, 1),
            created_at=self.created_at,
            updated_at=self.updated_at,
            aircraft=list(self.aircraft.values()),
            event_count=len(self.events),
        )


class SimulationManager:
    """Thread-safe manager for isolated simulation instances."""

    def __init__(self, nav_engine: NavigationEngine | None = None) -> None:
        self._lock = threading.Lock()
        self._nav_engine = nav_engine or NavigationEngine()
        self._instances: dict[str, SimulationInstance] = {}
        self._on_record_track = None

    def set_track_callback(self, callback) -> None:
        """Attach a non-blocking callback invoked on simulation updates."""
        self._on_record_track = callback
        with self._lock:
            for inst in self._instances.values():
                inst._on_record_track = callback

    def create(
        self, req: CreateSimulationRequest, simulation_id: str | None = None
    ) -> SimulationInstance:
        sim_id = simulation_id or f"sim-{uuid.uuid4().hex[:8]}"
        routes: dict[str, FlightRoute] = {}
        for cfg in req.aircraft_configs:
            route = self._nav_engine.plan_route(
                CreateRouteRequest(
                    origin_icao=cfg.origin_icao,
                    destination_icao=cfg.destination_icao,
                    aircraft_id=cfg.aircraft_id,
                    groundspeed_kts=cfg.cruise_speed_kts,
                )
            )
            routes[cfg.aircraft_id] = route

        instance = SimulationInstance(
            simulation_id=sim_id,
            name=req.name,
            configs=req.aircraft_configs,
            routes=routes,
            speed_multiplier=req.speed_multiplier,
            on_record_track=self._on_record_track,
        )
        with self._lock:
            self._instances[sim_id] = instance
        return instance

    def get(self, simulation_id: str) -> SimulationInstance | None:
        with self._lock:
            return self._instances.get(simulation_id)

    def list_all(self) -> SimulationListResponse:
        with self._lock:
            instances = list(self._instances.values())
        items = [inst.snapshot() for inst in instances]
        return SimulationListResponse(items=items, total=len(items))

    def divert_aircraft(
        self,
        simulation_id: str,
        aircraft_id: str,
        destination_ident: str,
        reason: str | None = None,
    ) -> SimulatedAircraftState | None:
        inst = self.get(simulation_id)
        if inst is None:
            return None
        return inst.divert_aircraft(
            aircraft_id=aircraft_id,
            destination_ident=destination_ident,
            airport_repo=self._nav_engine._airport_repo,
            reason=reason,
        )

    def seed_default(self) -> SimulationInstance | None:
        primary = self.get("sim-sg302")
        if primary is None:
            try:
                primary = self.create(
                    CreateSimulationRequest(
                        name="SG302 Demo (VOHS -> VIDP)",
                        speed_multiplier=20.0,
                        aircraft_configs=[
                            SimulationAircraftConfig(
                                aircraft_id="SG302",
                                callsign="SG302",
                                origin_icao="VOHS",
                                destination_icao="VIDP",
                                cruise_altitude_ft=35000.0,
                                cruise_speed_kts=450.0,
                                fuel_capacity_kg=19000.0,
                                fuel_remaining_kg=8000.0,
                                fuel_flow_kg_per_hour=2400.0,
                            )
                        ],
                    ),
                    simulation_id="sim-sg302",
                )
            except Exception:
                primary = None

        # Second demo: different route & critical fuel / elevated burn failure condition
        # so the Safety Engine and AI Decision Support immediately recommend diversion.
        if self.get("sim-ai404-emergency") is None:
            try:
                self.create(
                    CreateSimulationRequest(
                        name="AI404 Fuel Emergency (VOBL -> VIDP)",
                        speed_multiplier=10.0,
                        aircraft_configs=[
                            SimulationAircraftConfig(
                                aircraft_id="AI404",
                                callsign="AI404",
                                origin_icao="VOBL",
                                destination_icao="VIDP",
                                cruise_altitude_ft=33000.0,
                                cruise_speed_kts=440.0,
                                fuel_capacity_kg=19000.0,
                                fuel_remaining_kg=2600.0,
                                fuel_flow_kg_per_hour=2900.0,
                            )
                        ],
                    ),
                    simulation_id="sim-ai404-emergency",
                )
            except Exception:
                pass

        return primary
