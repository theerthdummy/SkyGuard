"""Transactional SQLite repository for Phase 5 Dispatcher Approvals & Audit History."""

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.models.dispatch import (
    DecisionHistoryEntry,
    DecisionListResponse,
    DecisionRecord,
    DecisionStatus,
    DecisionSummaryResponse,
)

DEFAULT_DISPATCH_DB_PATH = PROJECT_ROOT / "data" / "skyguard_dispatch.db"

DISPATCH_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dispatch_decisions (
    decision_id TEXT PRIMARY KEY,
    recommendation_id TEXT NOT NULL UNIQUE,
    safety_event_id TEXT,
    aircraft_id TEXT NOT NULL,
    simulation_id TEXT,
    decision_status TEXT NOT NULL,
    decision_reason TEXT,
    dispatcher_id TEXT,
    dispatcher_notes TEXT,
    recommendation_title TEXT,
    recommendation_category TEXT,
    recommendation_severity TEXT,
    highlight_airport_ident TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dispatch_decision_history (
    history_id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL,
    previous_status TEXT,
    new_status TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    reason TEXT,
    notes TEXT,
    timestamp TEXT NOT NULL,
    FOREIGN KEY (decision_id) REFERENCES dispatch_decisions(decision_id)
);

CREATE INDEX IF NOT EXISTS idx_decisions_status ON dispatch_decisions(decision_status);
CREATE INDEX IF NOT EXISTS idx_decisions_aircraft ON dispatch_decisions(aircraft_id);
CREATE INDEX IF NOT EXISTS idx_history_decision ON dispatch_decision_history(decision_id);
"""


class DuplicateDecisionError(ValueError):
    """Raised when a decision already exists for recommendation_id."""


class InvalidDecisionTransitionError(ValueError):
    """Raised when attempting an illegal status transition."""


class DecisionValidationError(ValueError):
    """Raised when required reason/notes are missing for a decision action."""


class DispatchRepository:
    """Thread-safe transactional SQLite repository for human-in-the-loop approvals."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DISPATCH_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(DISPATCH_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    @staticmethod
    def _row_to_decision(row: sqlite3.Row) -> DecisionRecord:
        return DecisionRecord(
            decision_id=row["decision_id"],
            recommendation_id=row["recommendation_id"],
            safety_event_id=row["safety_event_id"],
            aircraft_id=row["aircraft_id"],
            simulation_id=row["simulation_id"],
            decision_status=DecisionStatus(row["decision_status"]),
            decision_reason=row["decision_reason"],
            dispatcher_id=row["dispatcher_id"],
            dispatcher_notes=row["dispatcher_notes"],
            recommendation_title=row["recommendation_title"],
            recommendation_category=row["recommendation_category"],
            recommendation_severity=row["recommendation_severity"],
            highlight_airport_ident=row["highlight_airport_ident"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    @staticmethod
    def _row_to_history(row: sqlite3.Row) -> DecisionHistoryEntry:
        return DecisionHistoryEntry(
            history_id=row["history_id"],
            decision_id=row["decision_id"],
            previous_status=row["previous_status"],
            new_status=row["new_status"],
            actor_id=row["actor_id"],
            reason=row["reason"],
            notes=row["notes"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
        )

    def create_pending(
        self,
        *,
        recommendation_id: str,
        aircraft_id: str,
        dispatcher_id: str,
        safety_event_id: str | None = None,
        simulation_id: str | None = None,
        dispatcher_notes: str | None = None,
        recommendation_title: str | None = None,
        recommendation_category: str | None = None,
        recommendation_severity: str | None = None,
        highlight_airport_ident: str | None = None,
    ) -> DecisionRecord:
        now = datetime.now(tz=timezone.utc).isoformat()
        decision_id = f"dec-{uuid.uuid4().hex[:10]}"
        history_id = f"dh-{uuid.uuid4().hex[:10]}"

        conn = self._connect()
        try:
            conn.execute("BEGIN")
            conn.execute(
                """
                INSERT INTO dispatch_decisions (
                    decision_id, recommendation_id, safety_event_id,
                    aircraft_id, simulation_id, decision_status,
                    decision_reason, dispatcher_id, dispatcher_notes,
                    recommendation_title, recommendation_category,
                    recommendation_severity, highlight_airport_ident,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision_id,
                    recommendation_id,
                    safety_event_id,
                    aircraft_id,
                    simulation_id,
                    DecisionStatus.PENDING_REVIEW.value,
                    None,
                    dispatcher_id,
                    dispatcher_notes,
                    recommendation_title,
                    recommendation_category,
                    recommendation_severity,
                    highlight_airport_ident,
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO dispatch_decision_history (
                    history_id, decision_id, previous_status, new_status,
                    actor_id, reason, notes, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    history_id,
                    decision_id,
                    None,
                    DecisionStatus.PENDING_REVIEW.value,
                    dispatcher_id,
                    "Queued for human dispatcher review",
                    dispatcher_notes,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dispatch_decisions WHERE decision_id = ?", (decision_id,)
            ).fetchone()
            return self._row_to_decision(row)
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise DuplicateDecisionError(
                f"Decision already exists for recommendation '{recommendation_id}'."
            ) from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def apply_decision(
        self,
        *,
        decision_id: str,
        new_status: DecisionStatus,
        actor_id: str,
        reason: str | None = None,
        notes: str | None = None,
    ) -> DecisionRecord | None:
        if new_status == DecisionStatus.PENDING_REVIEW:
            raise InvalidDecisionTransitionError(
                "Cannot transition a decision back to PENDING_REVIEW."
            )
        if new_status == DecisionStatus.REJECTED and not (reason and reason.strip()):
            raise DecisionValidationError("Rejection requires a non-empty decision_reason.")
        if new_status == DecisionStatus.MODIFICATION_REQUESTED and not (notes and notes.strip()):
            raise DecisionValidationError(
                "Modification request requires explanatory dispatcher_notes."
            )

        now = datetime.now(tz=timezone.utc).isoformat()
        history_id = f"dh-{uuid.uuid4().hex[:10]}"

        conn = self._connect()
        try:
            conn.execute("BEGIN")
            row = conn.execute(
                "SELECT * FROM dispatch_decisions WHERE decision_id = ?", (decision_id,)
            ).fetchone()
            if row is None:
                conn.rollback()
                return None

            current_status = DecisionStatus(row["decision_status"])
            if current_status != DecisionStatus.PENDING_REVIEW:
                conn.rollback()
                raise InvalidDecisionTransitionError(
                    f"Only PENDING_REVIEW decisions can receive an initial decision "
                    f"(current: {current_status.value})."
                )

            conn.execute(
                """
                UPDATE dispatch_decisions
                SET decision_status = ?, decision_reason = ?, dispatcher_id = ?,
                    dispatcher_notes = ?, updated_at = ?
                WHERE decision_id = ?
                """,
                (
                    new_status.value,
                    reason.strip() if reason else None,
                    actor_id.strip(),
                    notes.strip() if notes else None,
                    now,
                    decision_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO dispatch_decision_history (
                    history_id, decision_id, previous_status, new_status,
                    actor_id, reason, notes, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    history_id,
                    decision_id,
                    current_status.value,
                    new_status.value,
                    actor_id.strip(),
                    reason.strip() if reason else None,
                    notes.strip() if notes else None,
                    now,
                ),
            )
            conn.commit()
            updated_row = conn.execute(
                "SELECT * FROM dispatch_decisions WHERE decision_id = ?", (decision_id,)
            ).fetchone()
            return self._row_to_decision(updated_row)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get(self, decision_id: str) -> DecisionRecord | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM dispatch_decisions WHERE decision_id = ?", (decision_id,)
            ).fetchone()
            return self._row_to_decision(row) if row else None
        finally:
            conn.close()

    def list_decisions(
        self,
        *,
        aircraft_id: str | None = None,
        severity: str | None = None,
        category: str | None = None,
        status: DecisionStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> DecisionListResponse:
        clauses: list[str] = []
        params: list = []
        if aircraft_id:
            clauses.append("aircraft_id = ?")
            params.append(aircraft_id)
        if severity:
            clauses.append("recommendation_severity = ?")
            params.append(severity)
        if category:
            clauses.append("recommendation_category = ?")
            params.append(category)
        if status:
            clauses.append("decision_status = ?")
            params.append(status.value)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        offset = (page - 1) * page_size

        conn = self._connect()
        try:
            total = conn.execute(
                f"SELECT COUNT(*) FROM dispatch_decisions {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT * FROM dispatch_decisions {where_sql}
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
            return DecisionListResponse(
                items=[self._row_to_decision(r) for r in rows],
                total=total,
                page=page,
                page_size=page_size,
            )
        finally:
            conn.close()

    def get_history(self, decision_id: str) -> list[DecisionHistoryEntry]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM dispatch_decision_history
                WHERE decision_id = ?
                ORDER BY timestamp ASC
                """,
                (decision_id,),
            ).fetchall()
            return [self._row_to_history(r) for r in rows]
        finally:
            conn.close()

    def summary(self) -> DecisionSummaryResponse:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT decision_status, COUNT(*) FROM dispatch_decisions GROUP BY decision_status"
            ).fetchall()
            counts = {r[0]: r[1] for r in rows}
            total = sum(counts.values())
            return DecisionSummaryResponse(
                total=total,
                pending_count=counts.get(DecisionStatus.PENDING_REVIEW.value, 0),
                approved_count=counts.get(DecisionStatus.APPROVED.value, 0),
                rejected_count=counts.get(DecisionStatus.REJECTED.value, 0),
                modification_requested_count=counts.get(
                    DecisionStatus.MODIFICATION_REQUESTED.value, 0
                ),
            )
        finally:
            conn.close()
