"""Independent Phase 7 Historical Replay Engine.

Uses lazy monotonic-clock advancement during playback (zero background threads)
and never mutates the live aircraft registry or active simulation state.
"""

import threading
import time
from bisect import bisect_right
from datetime import datetime, timedelta, timezone

from app.aviation.geo import initial_bearing_deg
from app.models.monitoring import MonitoringEvent
from app.models.replay import (
    PLAYBACK_SPEEDS,
    AircraftTrackPoint,
    ReplayPlaybackStatus,
    ReplayPosition,
    ReplayStateResponse,
    TrackDataOrigin,
    TrackGap,
)


def _pt_ts(pt: AircraftTrackPoint) -> datetime:
    ts = pt.source_timestamp or pt.recorded_at
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts


def _lerp(a: float | None, b: float | None, frac: float) -> float | None:
    if a is None or b is None:
        return a if a is not None else b
    return round(a + (b - a) * frac, 2)


def _lerp_heading(a: float | None, b: float | None, frac: float) -> float | None:
    if a is None or b is None:
        return a if a is not None else b
    diff = ((b - a + 540.0) % 360.0) - 180.0
    return round((a + diff * frac) % 360.0, 1)


def _lerp_lon(lon1: float, lon2: float, frac: float) -> float:
    diff = lon2 - lon1
    if diff > 180.0:
        diff -= 360.0
    elif diff < -180.0:
        diff += 360.0
    val = lon1 + diff * frac
    if val > 180.0:
        val -= 360.0
    elif val < -180.0:
        val += 360.0
    return round(val, 6)


def detect_gaps(
    points: list[AircraftTrackPoint], gap_threshold_seconds: float
) -> list[TrackGap]:
    gaps: list[TrackGap] = []
    for i in range(1, len(points)):
        t0 = _pt_ts(points[i - 1])
        t1 = _pt_ts(points[i])
        dt = (t1 - t0).total_seconds()
        if dt > gap_threshold_seconds:
            gaps.append(
                TrackGap(
                    start_timestamp=t0,
                    end_timestamp=t1,
                    gap_seconds=round(dt, 2),
                )
            )
    return gaps


class ReplayEngine:
    """Thread-safe historical playback engine with interpolation and event sync."""

    def __init__(
        self,
        sim_gap_threshold_seconds: float = 120.0,
        real_gap_threshold_seconds: float = 300.0,
        active_event_window_seconds: float = 5.0,
    ) -> None:
        self._lock = threading.Lock()
        self.sim_gap_threshold_seconds = sim_gap_threshold_seconds
        self.real_gap_threshold_seconds = real_gap_threshold_seconds
        self.active_event_window_seconds = active_event_window_seconds

        self._status = ReplayPlaybackStatus.IDLE
        self._aircraft_id: str | None = None
        self._simulation_id: str | None = None
        self._data_origin: TrackDataOrigin | None = None
        self._points: list[AircraftTrackPoint] = []
        self._timestamps: list[float] = []
        self._events: list[MonitoringEvent] = []
        self._gaps: list[TrackGap] = []
        self._speed: float = 1.0
        self._cursor_epoch: float | None = None
        self._last_wall_time: float | None = None
        self._message: str | None = None

    def _gap_threshold(self) -> float:
        if self._data_origin == TrackDataOrigin.REAL:
            return self.real_gap_threshold_seconds
        return self.sim_gap_threshold_seconds

    def load(
        self,
        aircraft_id: str,
        points: list[AircraftTrackPoint],
        events: list[MonitoringEvent] | None = None,
        *,
        simulation_id: str | None = None,
        data_origin: TrackDataOrigin | None = None,
    ) -> ReplayStateResponse:
        with self._lock:
            ordered = sorted(points, key=_pt_ts)
            self._aircraft_id = aircraft_id
            self._simulation_id = simulation_id or (
                ordered[0].simulation_id if ordered else None
            )
            self._data_origin = data_origin or (
                ordered[0].data_origin if ordered else None
            )
            self._points = ordered
            self._timestamps = [_pt_ts(p).timestamp() for p in ordered]
            self._events = sorted(
                events or [],
                key=lambda e: (
                    e.event_timestamp.replace(tzinfo=timezone.utc)
                    if e.event_timestamp.tzinfo is None
                    else e.event_timestamp
                ),
            )
            self._gaps = detect_gaps(ordered, self._gap_threshold())
            self._last_wall_time = None

            if not ordered:
                self._status = ReplayPlaybackStatus.IDLE
                self._cursor_epoch = None
                self._message = "No recorded track observations found for this selection."
            else:
                self._status = ReplayPlaybackStatus.PAUSED
                self._cursor_epoch = self._timestamps[0]
                self._message = (
                    "Single-observation track loaded."
                    if len(ordered) == 1
                    else None
                )
            return self._build_snapshot()

    def _sync_clock(self) -> None:
        if (
            self._status != ReplayPlaybackStatus.PLAYING
            or self._last_wall_time is None
            or not self._timestamps
            or self._cursor_epoch is None
        ):
            return
        now = time.monotonic()
        dt_real = max(0.0, now - self._last_wall_time)
        self._last_wall_time = now
        self._cursor_epoch += dt_real * self._speed
        end_epoch = self._timestamps[-1]
        if self._cursor_epoch >= end_epoch:
            self._cursor_epoch = end_epoch
            self._status = ReplayPlaybackStatus.ENDED
            self._last_wall_time = None

    def play(self) -> ReplayStateResponse:
        with self._lock:
            if not self._points:
                self._message = "Cannot play: no track loaded."
                return self._build_snapshot()
            if len(self._points) == 1:
                self._cursor_epoch = self._timestamps[0]
                self._status = ReplayPlaybackStatus.ENDED
                self._last_wall_time = None
                return self._build_snapshot()
            if self._status in (ReplayPlaybackStatus.ENDED, ReplayPlaybackStatus.STOPPED):
                self._cursor_epoch = self._timestamps[0]
            self._status = ReplayPlaybackStatus.PLAYING
            self._last_wall_time = time.monotonic()
            self._message = None
            return self._build_snapshot()

    def pause(self) -> ReplayStateResponse:
        with self._lock:
            self._sync_clock()
            if self._status == ReplayPlaybackStatus.PLAYING:
                self._status = ReplayPlaybackStatus.PAUSED
                self._last_wall_time = None
            return self._build_snapshot()

    def resume(self) -> ReplayStateResponse:
        return self.play()

    def stop(self) -> ReplayStateResponse:
        with self._lock:
            self._sync_clock()
            self._status = ReplayPlaybackStatus.STOPPED
            self._last_wall_time = None
            self._cursor_epoch = self._timestamps[0] if self._timestamps else None
            return self._build_snapshot()

    def seek(self, target: datetime) -> ReplayStateResponse:
        with self._lock:
            self._sync_clock()
            if not self._timestamps:
                return self._build_snapshot()
            dt = target if target.tzinfo else target.replace(tzinfo=timezone.utc)
            epoch = dt.timestamp()
            self._cursor_epoch = max(self._timestamps[0], min(self._timestamps[-1], epoch))
            if self._status == ReplayPlaybackStatus.ENDED and self._cursor_epoch < self._timestamps[-1]:
                self._status = ReplayPlaybackStatus.PAUSED
            elif self._status == ReplayPlaybackStatus.STOPPED:
                self._status = ReplayPlaybackStatus.PAUSED
            return self._build_snapshot()

    def set_speed(self, speed_multiplier: float) -> ReplayStateResponse:
        if speed_multiplier not in PLAYBACK_SPEEDS:
            raise ValueError(
                f"Unsupported playback speed {speed_multiplier}. "
                f"Allowed values: {PLAYBACK_SPEEDS}"
            )
        with self._lock:
            self._sync_clock()
            self._speed = speed_multiplier
            return self._build_snapshot()

    def step_forward(self) -> ReplayStateResponse:
        with self._lock:
            self._sync_clock()
            if not self._timestamps or self._cursor_epoch is None:
                return self._build_snapshot()
            idx = bisect_right(self._timestamps, self._cursor_epoch)
            idx = min(idx, len(self._timestamps) - 1)
            self._cursor_epoch = self._timestamps[idx]
            self._status = ReplayPlaybackStatus.PAUSED
            self._last_wall_time = None
            return self._build_snapshot()

    def step_backward(self) -> ReplayStateResponse:
        with self._lock:
            self._sync_clock()
            if not self._timestamps or self._cursor_epoch is None:
                return self._build_snapshot()
            idx = bisect_right(self._timestamps, self._cursor_epoch - 1e-6) - 1
            idx = max(0, idx)
            self._cursor_epoch = self._timestamps[idx]
            self._status = ReplayPlaybackStatus.PAUSED
            self._last_wall_time = None
            return self._build_snapshot()

    def snapshot(self) -> ReplayStateResponse:
        with self._lock:
            self._sync_clock()
            return self._build_snapshot()

    def _compute_position(self) -> tuple[ReplayPosition | None, int]:
        if not self._points or self._cursor_epoch is None:
            return None, 0

        cur = self._cursor_epoch
        # Clamp strictly — never extrapolate beyond first/last recorded observation
        if cur <= self._timestamps[0] or len(self._points) == 1:
            p = self._points[0]
            return (
                ReplayPosition(
                    aircraft_id=p.aircraft_id,
                    simulation_id=p.simulation_id,
                    data_origin=p.data_origin,
                    source=p.source,
                    timestamp=_pt_ts(p),
                    latitude=p.latitude,
                    longitude=p.longitude,
                    altitude_ft=p.altitude_ft,
                    groundspeed_kts=p.groundspeed_kts,
                    heading_deg=p.heading_deg,
                    vertical_rate_fpm=p.vertical_rate_fpm,
                    flight_phase=p.flight_phase,
                    is_interpolated=False,
                    in_gap=False,
                    observation_index=0,
                    prev_timestamp=_pt_ts(p),
                    next_timestamp=_pt_ts(self._points[1]) if len(self._points) > 1 else None,
                ),
                0,
            )

        if cur >= self._timestamps[-1]:
            p = self._points[-1]
            idx = len(self._points) - 1
            return (
                ReplayPosition(
                    aircraft_id=p.aircraft_id,
                    simulation_id=p.simulation_id,
                    data_origin=p.data_origin,
                    source=p.source,
                    timestamp=_pt_ts(p),
                    latitude=p.latitude,
                    longitude=p.longitude,
                    altitude_ft=p.altitude_ft,
                    groundspeed_kts=p.groundspeed_kts,
                    heading_deg=p.heading_deg,
                    vertical_rate_fpm=p.vertical_rate_fpm,
                    flight_phase=p.flight_phase,
                    is_interpolated=False,
                    in_gap=False,
                    observation_index=idx,
                    prev_timestamp=_pt_ts(self._points[idx - 1]),
                    next_timestamp=_pt_ts(p),
                ),
                idx,
            )

        right_idx = bisect_right(self._timestamps, cur)
        left_idx = max(0, right_idx - 1)
        p0 = self._points[left_idx]
        p1 = self._points[right_idx]
        t0 = self._timestamps[left_idx]
        t1 = self._timestamps[right_idx]
        span = t1 - t0

        # Exact match on observation timestamp
        if span <= 0 or abs(cur - t0) < 1e-4:
            return (
                ReplayPosition(
                    aircraft_id=p0.aircraft_id,
                    simulation_id=p0.simulation_id,
                    data_origin=p0.data_origin,
                    source=p0.source,
                    timestamp=_pt_ts(p0),
                    latitude=p0.latitude,
                    longitude=p0.longitude,
                    altitude_ft=p0.altitude_ft,
                    groundspeed_kts=p0.groundspeed_kts,
                    heading_deg=p0.heading_deg,
                    vertical_rate_fpm=p0.vertical_rate_fpm,
                    flight_phase=p0.flight_phase,
                    is_interpolated=False,
                    in_gap=False,
                    observation_index=left_idx,
                    prev_timestamp=_pt_ts(p0),
                    next_timestamp=_pt_ts(p1),
                ),
                left_idx,
            )

        # Observation gap: hold p0 cleanly instead of interpolating across missing data
        if span > self._gap_threshold():
            return (
                ReplayPosition(
                    aircraft_id=p0.aircraft_id,
                    simulation_id=p0.simulation_id,
                    data_origin=p0.data_origin,
                    source=p0.source,
                    timestamp=datetime.fromtimestamp(cur, tz=timezone.utc),
                    latitude=p0.latitude,
                    longitude=p0.longitude,
                    altitude_ft=p0.altitude_ft,
                    groundspeed_kts=p0.groundspeed_kts,
                    heading_deg=p0.heading_deg,
                    vertical_rate_fpm=p0.vertical_rate_fpm,
                    flight_phase=p0.flight_phase,
                    is_interpolated=False,
                    in_gap=True,
                    observation_index=left_idx,
                    prev_timestamp=_pt_ts(p0),
                    next_timestamp=_pt_ts(p1),
                ),
                left_idx,
            )

        frac = (cur - t0) / span
        heading = _lerp_heading(p0.heading_deg, p1.heading_deg, frac)
        if heading is None and (p0.latitude != p1.latitude or p0.longitude != p1.longitude):
            heading = round(initial_bearing_deg(p0.latitude, p0.longitude, p1.latitude, p1.longitude), 1)

        return (
            ReplayPosition(
                aircraft_id=p0.aircraft_id,
                simulation_id=p0.simulation_id,
                data_origin=p0.data_origin,
                source=p0.source,
                timestamp=datetime.fromtimestamp(cur, tz=timezone.utc),
                latitude=round(p0.latitude + (p1.latitude - p0.latitude) * frac, 6),
                longitude=_lerp_lon(p0.longitude, p1.longitude, frac),
                altitude_ft=_lerp(p0.altitude_ft, p1.altitude_ft, frac),
                groundspeed_kts=_lerp(p0.groundspeed_kts, p1.groundspeed_kts, frac),
                heading_deg=heading,
                vertical_rate_fpm=_lerp(p0.vertical_rate_fpm, p1.vertical_rate_fpm, frac),
                flight_phase=p0.flight_phase,
                is_interpolated=True,
                in_gap=False,
                observation_index=left_idx,
                prev_timestamp=_pt_ts(p0),
                next_timestamp=_pt_ts(p1),
            ),
            left_idx,
        )

    def _partition_events(
        self,
    ) -> tuple[list[MonitoringEvent], list[MonitoringEvent], list[MonitoringEvent]]:
        if not self._events or self._cursor_epoch is None:
            return [], [], list(self._events)
        past: list[MonitoringEvent] = []
        active: list[MonitoringEvent] = []
        upcoming: list[MonitoringEvent] = []
        win = self.active_event_window_seconds
        for ev in self._events:
            ts = ev.event_timestamp
            epoch = (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)).timestamp()
            if epoch < self._cursor_epoch - win:
                past.append(ev)
            elif epoch <= self._cursor_epoch + win:
                active.append(ev)
            else:
                upcoming.append(ev)
        return past, active, upcoming

    def _build_snapshot(self) -> ReplayStateResponse:
        first_dt = _pt_ts(self._points[0]) if self._points else None
        last_dt = _pt_ts(self._points[-1]) if self._points else None
        duration = (
            max(0.0, (last_dt - first_dt).total_seconds())
            if first_dt and last_dt
            else 0.0
        )
        cur_dt = (
            datetime.fromtimestamp(self._cursor_epoch, tz=timezone.utc)
            if self._cursor_epoch is not None
            else None
        )
        progress = 0.0
        if duration > 0 and self._cursor_epoch is not None and self._timestamps:
            progress = round(
                max(0.0, min(100.0, ((self._cursor_epoch - self._timestamps[0]) / duration) * 100.0)),
                2,
            )
        elif self._points and self._status == ReplayPlaybackStatus.ENDED:
            progress = 100.0

        pos, idx = self._compute_position()
        past, active, upcoming = self._partition_events()
        coords = [[p.longitude, p.latitude] for p in self._points]

        return ReplayStateResponse(
            status=self._status,
            aircraft_id=self._aircraft_id,
            simulation_id=self._simulation_id,
            data_origin=self._data_origin,
            speed_multiplier=self._speed,
            current_timestamp=cur_dt,
            first_timestamp=first_dt,
            last_timestamp=last_dt,
            duration_seconds=round(duration, 2),
            progress_pct=progress,
            point_count=len(self._points),
            current_index=idx,
            position=pos if self._status != ReplayPlaybackStatus.STOPPED else None,
            track_coordinates=coords,
            gaps=self._gaps,
            past_events=past,
            active_events=active,
            upcoming_events=upcoming,
            message=self._message,
        )
