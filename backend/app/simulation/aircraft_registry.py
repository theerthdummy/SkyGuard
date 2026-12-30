"""In-memory aircraft registry with strict REAL vs SIMULATED separation.

No movement, navigation, or fuel burn simulation is performed here.
"""

import logging
import math
import threading
from datetime import datetime, timezone

from app.database.airport_db_repository import AirportDBRepository
from app.models.aircraft import (
    AircraftFlight,
    AircraftFuel,
    AircraftIdentity,
    AircraftListResponse,
    AircraftPerformanceSpec,
    AircraftPosition,
    AircraftSource,
    AircraftState,
    CreateSimulatedAircraftRequest,
    FlightPhase,
    FlightStatus,
    UpdateAircraftStateRequest,
)

logger = logging.getLogger(__name__)

# Illustrative performance envelope only — NOT authoritative manufacturer data.
ILLUSTRATIVE_NARROWBODY_SPEC = AircraftPerformanceSpec(
    aircraft_type="NARROWBODY_ILLUSTRATIVE",
    max_operating_altitude_ft=39000.0,
    max_speed_kts=470.0,
    typical_cruise_speed_kts=450.0,
    fuel_capacity_kg=19000.0,
    typical_cruise_fuel_flow_kg_per_hour=2400.0,
    max_takeoff_weight_kg=None,
    max_landing_weight_kg=None,
    is_illustrative=True,
    notes=(
        "Illustrative generic narrowbody configuration for Phase 1B prototyping. "
        "Not authoritative manufacturer performance data."
    ),
)


class DuplicateAircraftError(ValueError):
    """Raised when registering an aircraft with an existing ID or ICAO24."""


class ImmutableSourceError(PermissionError):
    """Raised when attempting to modify or delete a REAL provider aircraft."""


class InvalidAirportReferenceError(ValueError):
    """Raised when origin or destination ICAO does not exist in the airport DB."""


class AircraftRegistry:
    """Thread-safe registry for real and simulated aircraft state records."""

    def __init__(self, airport_repo: AirportDBRepository | None = None) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, AircraftState] = {}
        self._icao24_index: dict[str, str] = {}
        self._airport_repo = airport_repo or AirportDBRepository()

    def _validate_airport_ref(self, icao: str | None) -> None:
        if not icao:
            return
        if not self._airport_repo.is_available:
            return
        if self._airport_repo.get_airport_detail(icao) is None:
            raise InvalidAirportReferenceError(
                f"Airport '{icao.upper()}' not found in the SkyGuard airport database."
            )

    def register(self, state: AircraftState, validate_airports: bool = True) -> AircraftState:
        """Register a new aircraft state, preventing duplicate IDs or ICAO24s."""
        aid = state.identity.aircraft_id.strip()
        icao24 = state.identity.icao24.strip().lower()

        if validate_airports and state.source == AircraftSource.SIMULATED:
            self._validate_airport_ref(state.flight.origin_icao)
            self._validate_airport_ref(state.flight.destination_icao)

        with self._lock:
            if aid in self._by_id:
                raise DuplicateAircraftError(f"Aircraft ID '{aid}' is already registered.")
            if icao24 in self._icao24_index:
                raise DuplicateAircraftError(
                    f"Aircraft ICAO24 '{icao24}' is already registered."
                )

            normalized = state.model_copy(
                update={
                    "identity": state.identity.model_copy(
                        update={"aircraft_id": aid, "icao24": icao24}
                    )
                }
            )
            self._by_id[aid] = normalized
            self._icao24_index[icao24] = aid
            return normalized

    def create_simulated(self, req: CreateSimulatedAircraftRequest) -> AircraftState:
        """Create and register a new SIMULATED aircraft."""
        state = AircraftState(
            identity=req.identity,
            position=req.position,
            fuel=req.fuel,
            flight=req.flight,
            source=AircraftSource.SIMULATED,
            timestamp=req.timestamp or datetime.now(tz=timezone.utc),
            simulation_id=req.simulation_id,
            performance_spec=ILLUSTRATIVE_NARROWBODY_SPEC,
        )
        return self.register(state, validate_airports=True)

    def upsert_real_observation(self, state: AircraftState) -> AircraftState:
        """Insert or refresh a REAL provider observation without touching SIMULATED records."""
        if state.source != AircraftSource.REAL:
            raise ValueError("upsert_real_observation accepts REAL source records only.")

        aid = state.identity.aircraft_id.strip()
        icao24 = state.identity.icao24.strip().lower()
        with self._lock:
            existing_id = self._icao24_index.get(icao24)
            if existing_id and self._by_id[existing_id].source == AircraftSource.SIMULATED:
                raise ImmutableSourceError(
                    f"Refusing to overwrite SIMULATED aircraft '{existing_id}' with REAL observation."
                )
            target_id = existing_id or aid
            normalized = state.model_copy(
                update={
                    "identity": state.identity.model_copy(
                        update={"aircraft_id": target_id, "icao24": icao24}
                    )
                }
            )
            self._by_id[target_id] = normalized
            self._icao24_index[icao24] = target_id
            return normalized

    def get_by_id(self, aircraft_id: str) -> AircraftState | None:
        with self._lock:
            return self._by_id.get(aircraft_id.strip())

    def get_by_icao24(self, icao24: str) -> AircraftState | None:
        key = icao24.strip().lower()
        with self._lock:
            aid = self._icao24_index.get(key)
            return self._by_id.get(aid) if aid else None

    def update_state(
        self, aircraft_id: str, patch: UpdateAircraftStateRequest
    ) -> AircraftState | None:
        """Update a SIMULATED aircraft state. Rejects REAL observations."""
        aid = aircraft_id.strip()
        with self._lock:
            current = self._by_id.get(aid)
            if current is None:
                return None
            if current.source == AircraftSource.REAL:
                raise ImmutableSourceError(
                    "REAL provider aircraft observations cannot be modified via API."
                )

            next_flight = patch.flight or current.flight
            if patch.flight is not None:
                self._validate_airport_ref(next_flight.origin_icao)
                self._validate_airport_ref(next_flight.destination_icao)

            next_fuel = patch.fuel or current.fuel
            # Cross-check updated fuel against existing capacity if omitted in patch
            if (
                next_fuel.fuel_remaining_kg is not None
                and next_fuel.fuel_capacity_kg is None
                and current.fuel.fuel_capacity_kg is not None
            ):
                if next_fuel.fuel_remaining_kg > current.fuel.fuel_capacity_kg:
                    raise ValueError(
                        "fuel_remaining_kg cannot exceed configured fuel_capacity_kg."
                    )
                next_fuel = next_fuel.model_copy(
                    update={"fuel_capacity_kg": current.fuel.fuel_capacity_kg}
                )

            updated = current.model_copy(
                update={
                    "position": patch.position or current.position,
                    "fuel": next_fuel,
                    "flight": next_flight,
                    "timestamp": patch.timestamp or datetime.now(tz=timezone.utc),
                }
            )
            self._by_id[aid] = updated
            return updated

    def remove(self, aircraft_id: str) -> bool:
        """Remove a SIMULATED aircraft. Refuses deletion of REAL observations."""
        aid = aircraft_id.strip()
        with self._lock:
            current = self._by_id.get(aid)
            if current is None:
                return False
            if current.source == AircraftSource.REAL:
                raise ImmutableSourceError(
                    "REAL provider aircraft observations cannot be deleted via API."
                )
            self._by_id.pop(aid, None)
            self._icao24_index.pop(current.identity.icao24.lower(), None)
            return True

    def list_aircraft(
        self,
        source: AircraftSource | None = None,
        flight_status: FlightStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> AircraftListResponse:
        with self._lock:
            items = list(self._by_id.values())

        if source is not None:
            items = [a for a in items if a.source == source]
        if flight_status is not None:
            items = [a for a in items if a.flight.flight_status == flight_status]

        total = len(items)
        start = (page - 1) * page_size
        end = start + page_size
        return AircraftListResponse(
            items=items[start:end],
            total=total,
            page=page,
            page_size=page_size,
            source_filter=source,
            status_filter=flight_status,
        )

    def seed_initial_sg302(self) -> AircraftState | None:
        """Seed the initial illustrative simulated aircraft SG302 (VOHS -> VIDP).

        Uses real VOHS and VIDP coordinates resolved from the Phase 1A airport DB.
        Does NOT move the aircraft.
        """
        if self.get_by_id("SG302") is not None:
            return self.get_by_id("SG302")

        origin = (
            self._airport_repo.get_airport_detail("VOHS")
            if self._airport_repo.is_available
            else None
        )
        dest = (
            self._airport_repo.get_airport_detail("VIDP")
            if self._airport_repo.is_available
            else None
        )

        # Real VOHS origin coordinates from DB when available
        lat = origin.airport.latitude if origin else 17.2403
        lon = origin.airport.longitude if origin else 78.4294

        # Compute static initial heading from VOHS toward VIDP if both resolved
        heading = None
        if origin and dest:
            lat1 = math.radians(origin.airport.latitude)
            lat2 = math.radians(dest.airport.latitude)
            dlon = math.radians(dest.airport.longitude - origin.airport.longitude)
            y = math.sin(dlon) * math.cos(lat2)
            x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
            heading = round((math.degrees(math.atan2(y, x)) + 360.0) % 360.0, 1)

        state = AircraftState(
            identity=AircraftIdentity(
                aircraft_id="SG302",
                icao24="sim302",
                callsign="SG302",
                registration="VT-SIM1",
                aircraft_type=ILLUSTRATIVE_NARROWBODY_SPEC.aircraft_type,
                operator="SkyGuard Simulation",
            ),
            position=AircraftPosition(
                latitude=lat,
                longitude=lon,
                altitude_ft=35000.0,
                groundspeed_kts=450.0,
                heading_deg=heading,
                vertical_rate_fpm=0.0,
            ),
            fuel=AircraftFuel(
                fuel_capacity_kg=ILLUSTRATIVE_NARROWBODY_SPEC.fuel_capacity_kg,
                fuel_remaining_kg=8000.0,
                fuel_flow_kg_per_hour=ILLUSTRATIVE_NARROWBODY_SPEC.typical_cruise_fuel_flow_kg_per_hour,
            ),
            flight=AircraftFlight(
                origin_icao="VOHS",
                destination_icao="VIDP",
                flight_phase=FlightPhase.CRUISE,
                flight_status=FlightStatus.ACTIVE,
            ),
            source=AircraftSource.SIMULATED,
            timestamp=datetime.now(tz=timezone.utc),
            simulation_id="phase1b-initial",
            performance_spec=ILLUSTRATIVE_NARROWBODY_SPEC,
        )
        return self.register(state, validate_airports=True)
