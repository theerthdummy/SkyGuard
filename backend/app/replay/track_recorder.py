"""Configurable, non-blocking track recorder for simulated and real aircraft."""

import logging
import time
from datetime import datetime, timezone

from app.database.track_repository import TrackRepository
from app.models.replay import AircraftTrackPoint, TrackDataOrigin
from app.models.simulation import SimulatedAircraftState
from app.models.traffic import LiveTrafficAircraft

logger = logging.getLogger(__name__)


class TrackRecorder:
    """Samples and persists aircraft positions without blocking simulation updates."""

    def __init__(
        self,
        repository: TrackRepository,
        sim_sample_interval_seconds: float = 1.0,
        real_sample_interval_seconds: float = 15.0,
        retention_days: int = 7,
    ) -> None:
        self.repository = repository
        self.sim_sample_interval_seconds = max(0.0, sim_sample_interval_seconds)
        self.real_sample_interval_seconds = max(0.0, real_sample_interval_seconds)
        self.retention_days = retention_days
        self._last_sim_recorded: dict[tuple[str, str], tuple[float, str | None]] = {}
        self._last_real_recorded: dict[str, float] = {}

    def record_simulated(
        self,
        simulation_id: str,
        aircraft_list: list[SimulatedAircraftState],
        *,
        force: bool = False,
        now_utc: datetime | None = None,
    ) -> int:
        if not aircraft_list:
            return 0
        mono_now = time.monotonic()
        ts = now_utc or datetime.now(tz=timezone.utc)
        batch: list[AircraftTrackPoint] = []

        for ac in aircraft_list:
            if not (-90.0 <= ac.latitude <= 90.0 and -180.0 <= ac.longitude <= 180.0):
                continue
            key = (simulation_id, ac.aircraft_id)
            prev = self._last_sim_recorded.get(key)
            phase_str = ac.flight_phase.value if hasattr(ac.flight_phase, "value") else str(ac.flight_phase)
            phase_changed = prev is not None and prev[1] != phase_str
            elapsed = (mono_now - prev[0]) if prev is not None else float("inf")

            if (
                not force
                and not phase_changed
                and not ac.arrived
                and not ac.fuel_exhausted
                and elapsed < self.sim_sample_interval_seconds
            ):
                continue

            batch.append(
                AircraftTrackPoint(
                    aircraft_id=ac.aircraft_id,
                    simulation_id=simulation_id,
                    data_origin=TrackDataOrigin.SIMULATED,
                    latitude=ac.latitude,
                    longitude=ac.longitude,
                    altitude_ft=ac.altitude_ft,
                    groundspeed_kts=ac.groundspeed_kts,
                    heading_deg=ac.heading_deg,
                    vertical_rate_fpm=ac.vertical_rate_fpm,
                    flight_phase=phase_str,
                    recorded_at=ts,
                    source_timestamp=ts,
                    source="simulation_engine",
                )
            )
            self._last_sim_recorded[key] = (mono_now, phase_str)

        if not batch:
            return 0
        try:
            return self.repository.record_points(batch)
        except Exception:
            logger.exception("Failed to persist simulated track points for %s", simulation_id)
            return 0

    def record_real_batch(
        self,
        aircraft_list: list[LiveTrafficAircraft],
        *,
        force: bool = False,
        now_utc: datetime | None = None,
    ) -> int:
        if not aircraft_list:
            return 0
        mono_now = time.monotonic()
        ts = now_utc or datetime.now(tz=timezone.utc)
        batch: list[AircraftTrackPoint] = []

        for ac in aircraft_list:
            if ac.latitude is None or ac.longitude is None:
                continue
            if not (-90.0 <= ac.latitude <= 90.0 and -180.0 <= ac.longitude <= 180.0):
                continue
            aid = (ac.callsign or ac.icao24).strip() or ac.icao24
            prev_mono = self._last_real_recorded.get(ac.icao24)
            if (
                not force
                and prev_mono is not None
                and (mono_now - prev_mono) < self.real_sample_interval_seconds
            ):
                continue

            batch.append(
                AircraftTrackPoint(
                    aircraft_id=aid,
                    simulation_id=None,
                    data_origin=TrackDataOrigin.REAL,
                    latitude=ac.latitude,
                    longitude=ac.longitude,
                    altitude_ft=(
                        ac.baro_altitude_ft
                        if ac.baro_altitude_ft is not None
                        else ac.geo_altitude_ft
                    ),
                    groundspeed_kts=ac.velocity_kts,
                    heading_deg=ac.true_track_deg,
                    vertical_rate_fpm=ac.vertical_rate_fpm,
                    flight_phase="GROUND" if ac.on_ground else "AIRBORNE" if ac.on_ground is False else None,
                    recorded_at=ts,
                    source_timestamp=ac.last_updated,
                    source=ac.provider or "opensky",
                )
            )
            self._last_real_recorded[ac.icao24] = mono_now

        if not batch:
            return 0
        try:
            return self.repository.record_points(batch)
        except Exception:
            logger.exception("Failed to persist real traffic track points")
            return 0

    def reset_simulation_cursor(self, simulation_id: str) -> None:
        self._last_sim_recorded = {
            k: v for k, v in self._last_sim_recorded.items() if k[0] != simulation_id
        }
