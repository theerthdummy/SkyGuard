"""Persistent SQLite WAL store for Phase 10C saved flight plans."""

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.flight_planner.models import FlightPlan

DEFAULT_PLANS_DB_PATH = PROJECT_ROOT / "data" / "skyguard_flight_plans.db"

PLANS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS flight_plans (
    plan_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    aircraft_id TEXT NOT NULL,
    departure_icao TEXT NOT NULL,
    destination_icao TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fp_aircraft ON flight_plans(aircraft_id);
CREATE INDEX IF NOT EXISTS idx_fp_dep_dest ON flight_plans(departure_icao, destination_icao);
"""


class FlightPlanRepository:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_PLANS_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(PLANS_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def save(self, plan: FlightPlan) -> FlightPlan:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO flight_plans (
                    plan_id, name, aircraft_id, departure_icao, destination_icao,
                    validation_status, created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(plan_id) DO UPDATE SET
                    name = excluded.name,
                    aircraft_id = excluded.aircraft_id,
                    departure_icao = excluded.departure_icao,
                    destination_icao = excluded.destination_icao,
                    validation_status = excluded.validation_status,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (
                    plan.plan_id,
                    plan.name,
                    plan.aircraft_id,
                    plan.departure_icao,
                    plan.destination_icao,
                    plan.validation_status.value,
                    plan.created_at.isoformat(),
                    plan.updated_at.isoformat(),
                    plan.model_dump_json(),
                ),
            )
            conn.commit()
            return plan
        finally:
            conn.close()

    def get(self, plan_id: str) -> FlightPlan | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT payload_json FROM flight_plans WHERE plan_id = ?",
                (plan_id,),
            ).fetchone()
            return FlightPlan.model_validate_json(row["payload_json"]) if row else None
        finally:
            conn.close()

    def list_all(self, *, q: str | None = None) -> list[FlightPlan]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT payload_json FROM flight_plans ORDER BY updated_at DESC"
            ).fetchall()
            items = [FlightPlan.model_validate_json(r["payload_json"]) for r in rows]
        finally:
            conn.close()

        if q:
            term = q.strip().lower()
            items = [
                p
                for p in items
                if term in p.plan_id.lower()
                or term in p.name.lower()
                or term in p.departure_icao.lower()
                or term in p.destination_icao.lower()
                or (p.aircraft_registration and term in p.aircraft_registration.lower())
            ]
        return items

    def duplicate(self, plan_id: str) -> FlightPlan | None:
        src = self.get(plan_id)
        if src is None:
            return None
        now = datetime.now(tz=timezone.utc)
        copy = src.model_copy(
            update={
                "plan_id": f"fp-{uuid.uuid4().hex[:8]}",
                "name": f"{src.name} (Copy)",
                "created_at": now,
                "updated_at": now,
            }
        )
        return self.save(copy)

    def delete(self, plan_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute("DELETE FROM flight_plans WHERE plan_id = ?", (plan_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()
