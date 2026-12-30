"""Persistent SQLite WAL store for Phase 9 diversion analyses & audit history."""

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.diversion.models import (
    DiversionAnalysis,
    DiversionAnalysisStatus,
    DiversionDecisionHistoryItem,
)

DEFAULT_DIVERSION_DB_PATH = PROJECT_ROOT / "data" / "skyguard_diversion.db"

DIVERSION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS diversion_analyses (
    analysis_id TEXT PRIMARY KEY,
    source_safety_event_id TEXT UNIQUE NOT NULL,
    aircraft_id TEXT NOT NULL,
    simulation_id TEXT,
    data_origin TEXT NOT NULL,
    trigger_category TEXT NOT NULL,
    trigger_severity TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_div_aircraft ON diversion_analyses(aircraft_id);
CREATE INDEX IF NOT EXISTS idx_div_status ON diversion_analyses(status);
CREATE INDEX IF NOT EXISTS idx_div_updated ON diversion_analyses(updated_at);

CREATE TABLE IF NOT EXISTS diversion_history (
    history_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    reason TEXT,
    notes TEXT,
    selected_candidate_ident TEXT,
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_div_hist_aid ON diversion_history(analysis_id, timestamp);
"""


class DiversionRepository:
    """Idempotent SQLite WAL repository for diversion analyses & immutable history."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DIVERSION_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(DIVERSION_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def get_by_event_id(self, event_id: str) -> DiversionAnalysis | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT payload_json FROM diversion_analyses WHERE source_safety_event_id = ?",
                (event_id,),
            ).fetchone()
            return DiversionAnalysis.model_validate_json(row["payload_json"]) if row else None
        finally:
            conn.close()

    def get(self, analysis_id: str) -> DiversionAnalysis | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT payload_json FROM diversion_analyses WHERE analysis_id = ?",
                (analysis_id,),
            ).fetchone()
            return DiversionAnalysis.model_validate_json(row["payload_json"]) if row else None
        finally:
            conn.close()

    def save(self, analysis: DiversionAnalysis) -> DiversionAnalysis:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO diversion_analyses (
                    analysis_id, source_safety_event_id, aircraft_id, simulation_id,
                    data_origin, trigger_category, trigger_severity, status,
                    created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(analysis_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (
                    analysis.analysis_id,
                    analysis.source_safety_event_id,
                    analysis.aircraft_id,
                    analysis.simulation_id,
                    analysis.data_origin,
                    analysis.trigger_category,
                    analysis.trigger_severity,
                    analysis.status.value,
                    analysis.created_at.isoformat(),
                    analysis.updated_at.isoformat(),
                    analysis.model_dump_json(),
                ),
            )
            conn.commit()
            return analysis
        finally:
            conn.close()

    def record_history(
        self,
        *,
        analysis_id: str,
        previous_status: str,
        new_status: str,
        actor_id: str,
        reason: str | None = None,
        notes: str | None = None,
        selected_candidate_ident: str | None = None,
    ) -> DiversionDecisionHistoryItem:
        item = DiversionDecisionHistoryItem(
            history_id=f"dvh-{uuid.uuid4().hex[:10]}",
            analysis_id=analysis_id,
            previous_status=previous_status,
            new_status=new_status,
            actor_id=actor_id,
            reason=reason,
            notes=notes,
            selected_candidate_ident=selected_candidate_ident,
            timestamp=datetime.now(tz=timezone.utc),
        )
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO diversion_history (
                    history_id, analysis_id, previous_status, new_status,
                    actor_id, reason, notes, selected_candidate_ident, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.history_id,
                    item.analysis_id,
                    item.previous_status,
                    item.new_status,
                    item.actor_id,
                    item.reason,
                    item.notes,
                    item.selected_candidate_ident,
                    item.timestamp.isoformat(),
                ),
            )
            conn.commit()
            return item
        finally:
            conn.close()

    def get_history(self, analysis_id: str) -> list[DiversionDecisionHistoryItem]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM diversion_history WHERE analysis_id = ? ORDER BY timestamp ASC",
                (analysis_id,),
            ).fetchall()
            return [
                DiversionDecisionHistoryItem(
                    history_id=r["history_id"],
                    analysis_id=r["analysis_id"],
                    previous_status=r["previous_status"],
                    new_status=r["new_status"],
                    actor_id=r["actor_id"],
                    reason=r["reason"],
                    notes=r["notes"],
                    selected_candidate_ident=r["selected_candidate_ident"],
                    timestamp=datetime.fromisoformat(r["timestamp"]),
                )
                for r in rows
            ]
        finally:
            conn.close()

    def list_analyses(
        self,
        *,
        aircraft_id: str | None = None,
        status: DiversionAnalysisStatus | None = None,
        limit: int = 50,
    ) -> list[DiversionAnalysis]:
        clauses: list[str] = []
        params: list = []
        if aircraft_id:
            clauses.append("aircraft_id = ?")
            params.append(aircraft_id)
        if status:
            clauses.append("status = ?")
            params.append(status.value)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT payload_json FROM diversion_analyses {where_sql} ORDER BY updated_at DESC LIMIT ?",
                [*params, limit],
            ).fetchall()
            return [DiversionAnalysis.model_validate_json(r["payload_json"]) for r in rows]
        finally:
            conn.close()
