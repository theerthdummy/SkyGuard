"""Persistent SQLite store for Phase 6 centralized operational events."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.models.monitoring import (
    EventCategory,
    EventDataOrigin,
    MonitoringEvent,
    MonitoringEventListResponse,
)

DEFAULT_MONITORING_DB_PATH = PROJECT_ROOT / "data" / "skyguard_monitoring.db"

MONITORING_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS operational_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    source_module TEXT NOT NULL,
    aircraft_id TEXT,
    simulation_id TEXT,
    recommendation_id TEXT,
    decision_id TEXT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    recorded_timestamp TEXT NOT NULL,
    location_json TEXT,
    metadata_json TEXT,
    data_origin TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mon_ts ON operational_events(event_timestamp);
CREATE INDEX IF NOT EXISTS idx_mon_aircraft ON operational_events(aircraft_id);
CREATE INDEX IF NOT EXISTS idx_mon_type ON operational_events(event_type);
CREATE INDEX IF NOT EXISTS idx_mon_severity ON operational_events(severity);
CREATE INDEX IF NOT EXISTS idx_mon_source ON operational_events(source_module);
CREATE INDEX IF NOT EXISTS idx_mon_origin ON operational_events(data_origin);
CREATE INDEX IF NOT EXISTS idx_mon_sim ON operational_events(simulation_id);
"""


class MonitoringRepository:
    """Idempotent SQLite persistence layer for operational events."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_MONITORING_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(MONITORING_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> MonitoringEvent:
        loc = json.loads(row["location_json"]) if row["location_json"] else None
        meta = json.loads(row["metadata_json"]) if row["metadata_json"] else {}
        return MonitoringEvent(
            event_id=row["event_id"],
            event_type=EventCategory(row["event_type"]),
            severity=row["severity"],
            source_module=row["source_module"],
            aircraft_id=row["aircraft_id"],
            simulation_id=row["simulation_id"],
            recommendation_id=row["recommendation_id"],
            decision_id=row["decision_id"],
            title=row["title"],
            description=row["description"],
            event_timestamp=datetime.fromisoformat(row["event_timestamp"]),
            recorded_timestamp=datetime.fromisoformat(row["recorded_timestamp"]),
            location=loc,
            metadata=meta,
            data_origin=EventDataOrigin(row["data_origin"]),
        )

    def record_event(self, ev: MonitoringEvent) -> bool:
        """Insert event idempotently (returns True if newly inserted)."""
        conn = self._connect()
        try:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO operational_events (
                    event_id, event_type, severity, source_module,
                    aircraft_id, simulation_id, recommendation_id, decision_id,
                    title, description, event_timestamp, recorded_timestamp,
                    location_json, metadata_json, data_origin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.event_id,
                    ev.event_type.value,
                    ev.severity,
                    ev.source_module,
                    ev.aircraft_id,
                    ev.simulation_id,
                    ev.recommendation_id,
                    ev.decision_id,
                    ev.title,
                    ev.description,
                    ev.event_timestamp.isoformat(),
                    ev.recorded_timestamp.isoformat(),
                    json.dumps(ev.location) if ev.location else None,
                    json.dumps(ev.metadata or {}),
                    ev.data_origin.value,
                ),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def record_many(self, events: list[MonitoringEvent]) -> int:
        if not events:
            return 0
        now_iso = datetime.now(tz=timezone.utc).isoformat()
        conn = self._connect()
        try:
            rows = [
                (
                    ev.event_id,
                    ev.event_type.value,
                    ev.severity,
                    ev.source_module,
                    ev.aircraft_id,
                    ev.simulation_id,
                    ev.recommendation_id,
                    ev.decision_id,
                    ev.title,
                    ev.description,
                    ev.event_timestamp.isoformat(),
                    now_iso,
                    json.dumps(ev.location) if ev.location else None,
                    json.dumps(ev.metadata or {}),
                    ev.data_origin.value,
                )
                for ev in events
            ]
            cur = conn.executemany(
                """
                INSERT OR IGNORE INTO operational_events (
                    event_id, event_type, severity, source_module,
                    aircraft_id, simulation_id, recommendation_id, decision_id,
                    title, description, event_timestamp, recorded_timestamp,
                    location_json, metadata_json, data_origin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            return max(cur.rowcount, 0)
        finally:
            conn.close()

    def get_event(self, event_id: str) -> MonitoringEvent | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM operational_events WHERE event_id = ?", (event_id,)
            ).fetchone()
            return self._row_to_event(row) if row else None
        finally:
            conn.close()

    def list_events(
        self,
        *,
        aircraft_id: str | None = None,
        simulation_id: str | None = None,
        event_type: EventCategory | None = None,
        severity: str | None = None,
        source_module: str | None = None,
        data_origin: EventDataOrigin | None = None,
        from_ts: str | None = None,
        to_ts: str | None = None,
        order: str = "desc",
        page: int = 1,
        page_size: int = 50,
    ) -> MonitoringEventListResponse:
        clauses: list[str] = []
        params: list[Any] = []
        if aircraft_id:
            clauses.append("aircraft_id = ?")
            params.append(aircraft_id)
        if simulation_id:
            clauses.append("simulation_id = ?")
            params.append(simulation_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type.value)
        if severity:
            clauses.append("severity = ?")
            params.append(severity.upper())
        if source_module:
            clauses.append("source_module = ?")
            params.append(source_module)
        if data_origin:
            clauses.append("data_origin = ?")
            params.append(data_origin.value)
        if from_ts:
            clauses.append("event_timestamp >= ?")
            params.append(from_ts)
        if to_ts:
            clauses.append("event_timestamp <= ?")
            params.append(to_ts)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        direction = "ASC" if order.lower() == "asc" else "DESC"
        offset = (page - 1) * page_size

        conn = self._connect()
        try:
            total = conn.execute(
                f"SELECT COUNT(*) FROM operational_events {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT * FROM operational_events {where_sql}
                ORDER BY event_timestamp {direction}
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
            return MonitoringEventListResponse(
                items=[self._row_to_event(r) for r in rows],
                total=total,
                page=page,
                page_size=page_size,
            )
        finally:
            conn.close()

    def count_all(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM operational_events").fetchone()[0]
        finally:
            conn.close()
