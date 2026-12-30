"""Persistent SQLite WAL repository for Phase 10J Recovery Intelligence."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT

DEFAULT_RECOVERY_DB_PATH = PROJECT_ROOT / "data" / "skyguard_recovery.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS recovery_incidents (
    incident_id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    simulation_id TEXT,
    simulation_run_id TEXT,
    aircraft_id TEXT,
    category TEXT NOT NULL,
    classification TEXT NOT NULL,
    implementation_status TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    state_flags_json TEXT NOT NULL,
    damage_status TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recovery_incident_audit (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    resulting_status TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (incident_id) REFERENCES recovery_incidents(incident_id)
);

CREATE INDEX IF NOT EXISTS idx_recovery_inc_status ON recovery_incidents(status);
CREATE INDEX IF NOT EXISTS idx_recovery_audit_inc ON recovery_incident_audit(incident_id);
"""


class RecoveryRepository:
    """Dedicated SQLite WAL store for Phase 10J scenario incidents & audit logs."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_RECOVERY_DB_PATH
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

    def save_incident(self, rec: dict[str, Any]) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO recovery_incidents (
                    incident_id, scenario_id, simulation_id, simulation_run_id,
                    aircraft_id, category, classification, implementation_status,
                    severity, status, state_flags_json, damage_status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(incident_id) DO UPDATE SET
                    status = excluded.status,
                    state_flags_json = excluded.state_flags_json,
                    updated_at = excluded.updated_at
                """,
                (
                    rec["incident_id"],
                    rec["scenario_id"],
                    rec.get("simulation_id"),
                    rec.get("simulation_run_id"),
                    rec.get("aircraft_id"),
                    rec["category"],
                    rec["classification"],
                    rec["implementation_status"],
                    rec["severity"],
                    rec["status"],
                    json.dumps(rec.get("state_flags") or {}),
                    rec.get("damage_status"),
                    rec.get("created_at") or now,
                    now,
                ),
            )
            conn.commit()

    def append_audit(
        self, incident_id: str, actor: str, action: str, resulting_status: str, detail: str | None = None
    ) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO recovery_incident_audit (
                    incident_id, actor, action, resulting_status, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (incident_id, actor, action, resulting_status, detail, now),
            )
            conn.commit()

    def list_incidents(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM recovery_incidents ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["state_flags"] = json.loads(d.pop("state_flags_json") or "{}")
            out.append(d)
        return out

    def stats(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM recovery_incidents GROUP BY status"
            ).fetchall()
        by_status = {r["status"]: r["cnt"] for r in rows}
        return {"total_incidents": sum(by_status.values()), "by_status": by_status}
