"""Persistent SQLite store for Phase 7 historical aircraft track observations."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.models.replay import (
    AircraftTrackPoint,
    ReplayFlightSummary,
    TrackDataOrigin,
)

DEFAULT_TRACKS_DB_PATH = PROJECT_ROOT / "data" / "skyguard_tracks.db"

TRACKS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS aircraft_track_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aircraft_id TEXT NOT NULL,
    simulation_id TEXT,
    data_origin TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    altitude_ft REAL,
    groundspeed_kts REAL,
    heading_deg REAL,
    vertical_rate_fpm REAL,
    flight_phase TEXT,
    recorded_at TEXT NOT NULL,
    source_timestamp TEXT,
    source TEXT NOT NULL,
    dedup_key TEXT UNIQUE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trk_aircraft ON aircraft_track_points(aircraft_id);
CREATE INDEX IF NOT EXISTS idx_trk_sim ON aircraft_track_points(simulation_id);
CREATE INDEX IF NOT EXISTS idx_trk_origin ON aircraft_track_points(data_origin);
CREATE INDEX IF NOT EXISTS idx_trk_recorded ON aircraft_track_points(recorded_at);
CREATE INDEX IF NOT EXISTS idx_trk_lookup ON aircraft_track_points(aircraft_id, simulation_id, recorded_at);
"""


def _make_dedup_key(pt: AircraftTrackPoint) -> str:
    ts = (pt.source_timestamp or pt.recorded_at).isoformat()
    sim = pt.simulation_id or ""
    return (
        f"{pt.data_origin.value}|{pt.aircraft_id}|{sim}|{ts}|"
        f"{pt.latitude:.5f}|{pt.longitude:.5f}"
    )


class TrackRepository:
    """Indexed, idempotent SQLite persistence layer for historical track points."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_TRACKS_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(TRACKS_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    @staticmethod
    def _row_to_point(row: sqlite3.Row) -> AircraftTrackPoint:
        return AircraftTrackPoint(
            id=row["id"],
            aircraft_id=row["aircraft_id"],
            simulation_id=row["simulation_id"],
            data_origin=TrackDataOrigin(row["data_origin"]),
            latitude=row["latitude"],
            longitude=row["longitude"],
            altitude_ft=row["altitude_ft"],
            groundspeed_kts=row["groundspeed_kts"],
            heading_deg=row["heading_deg"],
            vertical_rate_fpm=row["vertical_rate_fpm"],
            flight_phase=row["flight_phase"],
            recorded_at=datetime.fromisoformat(row["recorded_at"]),
            source_timestamp=(
                datetime.fromisoformat(row["source_timestamp"])
                if row["source_timestamp"]
                else None
            ),
            source=row["source"],
        )

    def record_point(self, pt: AircraftTrackPoint) -> bool:
        return self.record_points([pt]) > 0

    def record_points(self, points: list[AircraftTrackPoint]) -> int:
        """Batch-insert track points idempotently (returns newly inserted count)."""
        if not points:
            return 0
        rows = [
            (
                pt.aircraft_id,
                pt.simulation_id,
                pt.data_origin.value,
                pt.latitude,
                pt.longitude,
                pt.altitude_ft,
                pt.groundspeed_kts,
                pt.heading_deg,
                pt.vertical_rate_fpm,
                pt.flight_phase,
                pt.recorded_at.isoformat(),
                pt.source_timestamp.isoformat() if pt.source_timestamp else None,
                pt.source,
                _make_dedup_key(pt),
            )
            for pt in points
        ]
        conn = self._connect()
        try:
            before = conn.total_changes
            conn.executemany(
                """
                INSERT OR IGNORE INTO aircraft_track_points (
                    aircraft_id, simulation_id, data_origin,
                    latitude, longitude, altitude_ft, groundspeed_kts,
                    heading_deg, vertical_rate_fpm, flight_phase,
                    recorded_at, source_timestamp, source, dedup_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            return conn.total_changes - before
        finally:
            conn.close()

    def count_all(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM aircraft_track_points").fetchone()[0]
        finally:
            conn.close()

    def list_flights(
        self,
        *,
        aircraft_id: str | None = None,
        simulation_id: str | None = None,
        data_origin: TrackDataOrigin | None = None,
        from_ts: str | None = None,
        to_ts: str | None = None,
    ) -> list[ReplayFlightSummary]:
        clauses: list[str] = []
        params: list[Any] = []
        if aircraft_id:
            clauses.append("aircraft_id = ?")
            params.append(aircraft_id)
        if simulation_id:
            clauses.append("simulation_id = ?")
            params.append(simulation_id)
        if data_origin:
            clauses.append("data_origin = ?")
            params.append(data_origin.value)
        if from_ts:
            clauses.append("recorded_at >= ?")
            params.append(from_ts)
        if to_ts:
            clauses.append("recorded_at <= ?")
            params.append(to_ts)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self._connect()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    aircraft_id,
                    simulation_id,
                    data_origin,
                    MAX(source) AS source,
                    MIN(COALESCE(source_timestamp, recorded_at)) AS first_ts,
                    MAX(COALESCE(source_timestamp, recorded_at)) AS last_ts,
                    COUNT(*) AS point_count,
                    MIN(altitude_ft) AS min_alt,
                    MAX(altitude_ft) AS max_alt,
                    MAX(groundspeed_kts) AS max_gs
                FROM aircraft_track_points
                {where_sql}
                GROUP BY aircraft_id, simulation_id, data_origin
                ORDER BY last_ts DESC
                """,
                params,
            ).fetchall()

            summaries: list[ReplayFlightSummary] = []
            for r in rows:
                first_dt = datetime.fromisoformat(r["first_ts"])
                last_dt = datetime.fromisoformat(r["last_ts"])
                duration = max(0.0, (last_dt - first_dt).total_seconds())
                summaries.append(
                    ReplayFlightSummary(
                        aircraft_id=r["aircraft_id"],
                        simulation_id=r["simulation_id"],
                        data_origin=TrackDataOrigin(r["data_origin"]),
                        source=r["source"],
                        recording_date=first_dt.strftime("%Y-%m-%d"),
                        first_timestamp=first_dt,
                        last_timestamp=last_dt,
                        duration_seconds=round(duration, 2),
                        point_count=r["point_count"],
                        min_altitude_ft=r["min_alt"],
                        max_altitude_ft=r["max_alt"],
                        max_groundspeed_kts=r["max_gs"],
                    )
                )
            return summaries
        finally:
            conn.close()

    def get_track(
        self,
        aircraft_id: str,
        *,
        simulation_id: str | None = None,
        data_origin: TrackDataOrigin | None = None,
        from_ts: str | None = None,
        to_ts: str | None = None,
        sample_step: int = 1,
        max_points: int | None = None,
    ) -> tuple[list[AircraftTrackPoint], int, int]:
        """Return (points, total_matching_points, effective_sample_step)."""
        clauses = ["aircraft_id = ?"]
        params: list[Any] = [aircraft_id]
        if simulation_id is not None:
            clauses.append("simulation_id = ?")
            params.append(simulation_id)
        if data_origin is not None:
            clauses.append("data_origin = ?")
            params.append(data_origin.value)
        if from_ts:
            clauses.append("COALESCE(source_timestamp, recorded_at) >= ?")
            params.append(from_ts)
        if to_ts:
            clauses.append("COALESCE(source_timestamp, recorded_at) <= ?")
            params.append(to_ts)

        where_sql = f"WHERE {' AND '.join(clauses)}"
        conn = self._connect()
        try:
            rows = conn.execute(
                f"""
                SELECT * FROM aircraft_track_points
                {where_sql}
                ORDER BY COALESCE(source_timestamp, recorded_at) ASC, id ASC
                """,
                params,
            ).fetchall()
        finally:
            conn.close()

        total = len(rows)
        if total == 0:
            return [], 0, 1

        step = max(1, sample_step)
        if max_points and max_points > 0 and (total // step) > max_points:
            step = max(step, (total + max_points - 1) // max_points)

        selected = rows[::step]
        # Always include final observation so track endpoint is exact
        if selected[-1]["id"] != rows[-1]["id"]:
            selected.append(rows[-1])

        return [self._row_to_point(r) for r in selected], total, step

    def prune_older_than(self, retention_days: int) -> int:
        if retention_days <= 0:
            return 0
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=retention_days)).isoformat()
        conn = self._connect()
        try:
            cur = conn.execute(
                "DELETE FROM aircraft_track_points WHERE recorded_at < ?",
                (cutoff,),
            )
            conn.commit()
            return max(cur.rowcount, 0)
        finally:
            conn.close()
