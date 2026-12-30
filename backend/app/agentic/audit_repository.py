"""Append-only SQLite WAL audit repository for Phase 10H.3 LangGraph decisions & executions.

Uses a dedicated database (data/skyguard_agentic_audit.db) so no existing
SkyGuard SQLite database is altered or migrated.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT

DEFAULT_AUDIT_DB_PATH = PROJECT_ROOT / "data" / "skyguard_agentic_audit.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS agentic_audit_log (
    audit_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    source_event_id TEXT,
    aircraft_id TEXT,
    simulation_run_id TEXT,
    action TEXT NOT NULL,
    selected_alternate TEXT,
    reason TEXT,
    actor TEXT NOT NULL,
    previous_status TEXT,
    resulting_status TEXT NOT NULL,
    execution_outcome TEXT,
    failure_explanation TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agentic_audit_thread ON agentic_audit_log(thread_id, created_at);
CREATE INDEX IF NOT EXISTS idx_agentic_audit_event ON agentic_audit_log(source_event_id);

CREATE TABLE IF NOT EXISTS agentic_workflow_executions (
    thread_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    selected_alternate TEXT,
    simulation_id TEXT,
    simulation_run_id TEXT,
    executed_at TEXT,
    execution_result_json TEXT,
    updated_at TEXT NOT NULL
);
"""


class AgenticAuditRepository:
    """Thread-safe append-only audit store for LangGraph approvals & executions."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_AUDIT_DB_PATH
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def append_audit(
        self,
        *,
        thread_id: str,
        action: str,
        actor: str,
        resulting_status: str,
        source_event_id: str | None = None,
        aircraft_id: str | None = None,
        simulation_run_id: str | None = None,
        selected_alternate: str | None = None,
        reason: str | None = None,
        previous_status: str | None = None,
        execution_outcome: str | None = None,
        failure_explanation: str | None = None,
    ) -> dict[str, Any]:
        entry = {
            "audit_id": f"aud-{uuid.uuid4().hex[:12]}",
            "thread_id": thread_id,
            "source_event_id": source_event_id,
            "aircraft_id": aircraft_id,
            "simulation_run_id": simulation_run_id,
            "action": action,
            "selected_alternate": selected_alternate,
            "reason": reason,
            "actor": actor,
            "previous_status": previous_status,
            "resulting_status": resulting_status,
            "execution_outcome": execution_outcome,
            "failure_explanation": failure_explanation,
            "created_at": datetime.now(tz=timezone.utc).isoformat(),
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agentic_audit_log (
                    audit_id, thread_id, source_event_id, aircraft_id,
                    simulation_run_id, action, selected_alternate, reason,
                    actor, previous_status, resulting_status,
                    execution_outcome, failure_explanation, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["audit_id"],
                    entry["thread_id"],
                    entry["source_event_id"],
                    entry["aircraft_id"],
                    entry["simulation_run_id"],
                    entry["action"],
                    entry["selected_alternate"],
                    entry["reason"],
                    entry["actor"],
                    entry["previous_status"],
                    entry["resulting_status"],
                    entry["execution_outcome"],
                    entry["failure_explanation"],
                    entry["created_at"],
                ),
            )
            conn.commit()
        return entry

    def get_history(self, thread_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM agentic_audit_log
                WHERE thread_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (thread_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_known_thread_ids(self) -> list[str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT thread_id FROM agentic_audit_log ORDER BY thread_id"
            ).fetchall()
        return [r["thread_id"] for r in rows]

    def get_execution_record(self, thread_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM agentic_workflow_executions WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def save_execution_record(
        self,
        *,
        thread_id: str,
        status: str,
        selected_alternate: str | None = None,
        simulation_id: str | None = None,
        simulation_run_id: str | None = None,
        execution_result_json: str | None = None,
    ) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agentic_workflow_executions (
                    thread_id, status, selected_alternate, simulation_id,
                    simulation_run_id, executed_at, execution_result_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    status = excluded.status,
                    selected_alternate = COALESCE(excluded.selected_alternate, agentic_workflow_executions.selected_alternate),
                    simulation_id = COALESCE(excluded.simulation_id, agentic_workflow_executions.simulation_id),
                    simulation_run_id = COALESCE(excluded.simulation_run_id, agentic_workflow_executions.simulation_run_id),
                    executed_at = COALESCE(excluded.executed_at, agentic_workflow_executions.executed_at),
                    execution_result_json = COALESCE(excluded.execution_result_json, agentic_workflow_executions.execution_result_json),
                    updated_at = excluded.updated_at
                """,
                (
                    thread_id,
                    status,
                    selected_alternate,
                    simulation_id,
                    simulation_run_id,
                    now if status == "EXECUTED" else None,
                    execution_result_json,
                    now,
                ),
            )
            conn.commit()
