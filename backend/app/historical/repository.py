"""Persistent SQLite WAL store for Phase 10E historical import metadata."""

import sqlite3
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.historical.models import HistoricalImportRecord

DEFAULT_IMPORTS_DB_PATH = PROJECT_ROOT / "data" / "skyguard_historical_imports.db"

IMPORTS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS historical_imports (
    import_id TEXT PRIMARY KEY,
    query_hash TEXT UNIQUE NOT NULL,
    provider TEXT NOT NULL,
    icao24 TEXT,
    callsign TEXT,
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    status TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hist_imp_time ON historical_imports(imported_at);
"""


class HistoricalImportRepository:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_IMPORTS_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(IMPORTS_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def get_by_hash(self, query_hash: str) -> HistoricalImportRecord | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT payload_json FROM historical_imports WHERE query_hash = ?",
                (query_hash,),
            ).fetchone()
            return HistoricalImportRecord.model_validate_json(row["payload_json"]) if row else None
        finally:
            conn.close()

    def get(self, import_id: str) -> HistoricalImportRecord | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT payload_json FROM historical_imports WHERE import_id = ?",
                (import_id,),
            ).fetchone()
            return HistoricalImportRecord.model_validate_json(row["payload_json"]) if row else None
        finally:
            conn.close()

    def save(self, rec: HistoricalImportRecord) -> HistoricalImportRecord:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO historical_imports (
                    import_id, query_hash, provider, icao24, callsign,
                    start_utc, end_utc, status, imported_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(query_hash) DO UPDATE SET
                    status = excluded.status,
                    imported_at = excluded.imported_at,
                    payload_json = excluded.payload_json
                """,
                (
                    rec.import_id,
                    rec.query_hash,
                    rec.provider,
                    rec.icao24,
                    rec.callsign,
                    rec.start_utc.isoformat(),
                    rec.end_utc.isoformat(),
                    rec.status.value,
                    rec.imported_at.isoformat(),
                    rec.model_dump_json(),
                ),
            )
            conn.commit()
            return rec
        finally:
            conn.close()

    def list_all(self, limit: int = 50) -> list[HistoricalImportRecord]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT payload_json FROM historical_imports ORDER BY imported_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [HistoricalImportRecord.model_validate_json(r["payload_json"]) for r in rows]
        finally:
            conn.close()

    def count_all(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM historical_imports").fetchone()[0]
        finally:
            conn.close()
