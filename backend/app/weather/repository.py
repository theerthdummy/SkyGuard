"""Persistent SQLite store for Phase 8 weather observations and advisories."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.weather.models import WeatherAdvisory, WeatherObservation

DEFAULT_WEATHER_DB_PATH = PROJECT_ROOT / "data" / "skyguard_weather.db"

WEATHER_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS weather_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id TEXT NOT NULL,
    observation_time TEXT,
    retrieved_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    dedup_key TEXT UNIQUE NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wx_obs_station ON weather_observations(station_id, observation_time);

CREATE TABLE IF NOT EXISTS weather_advisories (
    advisory_id TEXT PRIMARY KEY,
    advisory_type TEXT NOT NULL,
    hazard_type TEXT,
    valid_from TEXT,
    valid_to TEXT,
    retrieved_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wx_adv_valid ON weather_advisories(valid_to);
"""


class WeatherRepository:
    """Idempotent SQLite persistence layer for weather observations & advisories."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_WEATHER_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(WEATHER_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def save_observations(self, observations: list[WeatherObservation]) -> int:
        if not observations:
            return 0
        rows = [
            (
                obs.station_id,
                obs.observation_time.isoformat() if obs.observation_time else None,
                obs.retrieved_at.isoformat(),
                obs.model_dump_json(),
                f"{obs.station_id}|{(obs.observation_time or obs.retrieved_at).isoformat()}",
            )
            for obs in observations
        ]
        conn = self._connect()
        try:
            before = conn.total_changes
            conn.executemany(
                """
                INSERT OR IGNORE INTO weather_observations
                    (station_id, observation_time, retrieved_at, payload_json, dedup_key)
                VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            return conn.total_changes - before
        finally:
            conn.close()

    def save_advisories(self, advisories: list[WeatherAdvisory]) -> int:
        if not advisories:
            return 0
        rows = [
            (
                adv.advisory_id,
                adv.advisory_type,
                adv.hazard_type,
                adv.valid_from.isoformat() if adv.valid_from else None,
                adv.valid_to.isoformat() if adv.valid_to else None,
                adv.retrieved_at.isoformat(),
                adv.model_dump_json(),
            )
            for adv in advisories
        ]
        conn = self._connect()
        try:
            before = conn.total_changes
            conn.executemany(
                """
                INSERT OR REPLACE INTO weather_advisories
                    (advisory_id, advisory_type, hazard_type, valid_from, valid_to, retrieved_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            return conn.total_changes - before
        finally:
            conn.close()

    def get_historical_observation(
        self, station_id: str, target_time: datetime
    ) -> WeatherObservation | None:
        """Return latest stored observation at or before target_time (never current weather)."""
        ts = target_time if target_time.tzinfo else target_time.replace(tzinfo=timezone.utc)
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT payload_json FROM weather_observations
                WHERE station_id = ? AND observation_time IS NOT NULL AND observation_time <= ?
                ORDER BY observation_time DESC LIMIT 1
                """,
                (station_id.upper(), ts.isoformat()),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            return None
        obs = WeatherObservation.model_validate_json(row["payload_json"])
        return obs.model_copy(update={"is_historical": True})

    def count_observations(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM weather_observations").fetchone()[0]
        finally:
            conn.close()

    def count_advisories(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM weather_advisories").fetchone()[0]
        finally:
            conn.close()
