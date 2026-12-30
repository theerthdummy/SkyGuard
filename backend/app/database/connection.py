"""SQLite database connection and schema initialization for SkyGuard.

SQLite with WAL mode and composite bounding-box/relational indexes is used
because PostgreSQL/PostGIS is not installed in this environment. The schema
mirrors a normalized PostgreSQL/PostGIS design for straightforward migration.
"""

import sqlite3
from pathlib import Path

from app.core.config import PROJECT_ROOT

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "skyguard_airports.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS countries (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    continent TEXT,
    source TEXT NOT NULL DEFAULT 'ourairports',
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS regions (
    code TEXT PRIMARY KEY,
    local_code TEXT,
    name TEXT NOT NULL,
    continent TEXT,
    iso_country TEXT,
    source TEXT NOT NULL DEFAULT 'ourairports',
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS airports (
    id INTEGER PRIMARY KEY,
    ident TEXT NOT NULL UNIQUE,
    icao_code TEXT,
    iata_code TEXT,
    name TEXT NOT NULL,
    type TEXT,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    elevation_ft REAL,
    continent TEXT,
    iso_country TEXT,
    iso_region TEXT,
    municipality TEXT,
    scheduled_service TEXT,
    gps_code TEXT,
    local_code TEXT,
    source TEXT NOT NULL DEFAULT 'ourairports',
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runways (
    id INTEGER PRIMARY KEY,
    airport_ident TEXT NOT NULL,
    length_ft REAL,
    width_ft REAL,
    surface TEXT,
    lighted INTEGER,
    closed INTEGER,
    low_end_ident TEXT,
    high_end_ident TEXT,
    low_end_latitude REAL,
    low_end_longitude REAL,
    high_end_latitude REAL,
    high_end_longitude REAL,
    source TEXT NOT NULL DEFAULT 'ourairports',
    last_updated TEXT NOT NULL,
    FOREIGN KEY (airport_ident) REFERENCES airports(ident) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS airport_frequencies (
    id INTEGER PRIMARY KEY,
    airport_ident TEXT NOT NULL,
    type TEXT,
    description TEXT,
    frequency_mhz REAL,
    source TEXT NOT NULL DEFAULT 'ourairports',
    last_updated TEXT NOT NULL,
    FOREIGN KEY (airport_ident) REFERENCES airports(ident) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS navaids (
    id INTEGER PRIMARY KEY,
    identifier TEXT,
    name TEXT,
    type TEXT,
    latitude REAL,
    longitude REAL,
    frequency_khz REAL,
    associated_airport TEXT,
    source TEXT NOT NULL DEFAULT 'ourairports',
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    airports_ingested INTEGER NOT NULL DEFAULT 0,
    runways_ingested INTEGER NOT NULL DEFAULT 0,
    frequencies_ingested INTEGER NOT NULL DEFAULT 0,
    navaids_ingested INTEGER NOT NULL DEFAULT 0,
    countries_ingested INTEGER NOT NULL DEFAULT 0,
    regions_ingested INTEGER NOT NULL DEFAULT 0,
    duplicate_airports INTEGER NOT NULL DEFAULT 0,
    missing_identifiers INTEGER NOT NULL DEFAULT 0,
    invalid_coordinates INTEGER NOT NULL DEFAULT 0,
    missing_runway_geometry INTEGER NOT NULL DEFAULT 0,
    orphan_runways INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

-- Relational and bounding-box indexes
CREATE INDEX IF NOT EXISTS idx_airports_lat_lon ON airports(latitude, longitude);
CREATE INDEX IF NOT EXISTS idx_airports_type_lat_lon ON airports(type, latitude, longitude);
CREATE INDEX IF NOT EXISTS idx_airports_icao ON airports(icao_code);
CREATE INDEX IF NOT EXISTS idx_airports_iata ON airports(iata_code);
CREATE INDEX IF NOT EXISTS idx_airports_country ON airports(iso_country);
CREATE INDEX IF NOT EXISTS idx_airports_name ON airports(name);
CREATE INDEX IF NOT EXISTS idx_runways_airport_ident ON runways(airport_ident);
CREATE INDEX IF NOT EXISTS idx_runways_length ON runways(length_ft);
CREATE INDEX IF NOT EXISTS idx_runways_closed ON runways(closed);
CREATE INDEX IF NOT EXISTS idx_frequencies_airport_ident ON airport_frequencies(airport_ident);
CREATE INDEX IF NOT EXISTS idx_navaids_airport ON navaids(associated_airport);
CREATE INDEX IF NOT EXISTS idx_navaids_lat_lon ON navaids(latitude, longitude);
"""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection."""
    target = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create tables and indexes if they do not already exist."""
    conn.executescript(SCHEMA_SQL)
    conn.commit()
