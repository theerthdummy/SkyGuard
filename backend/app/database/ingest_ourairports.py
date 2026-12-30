"""Repeatable ingestion pipeline for global OurAirports CSV datasets.

Usage:
    cd backend
    .\\.venv\\Scripts\\python.exe -m app.database.ingest_ourairports
"""

import csv
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.database.connection import DEFAULT_DB_PATH, get_connection, init_schema

logger = logging.getLogger(__name__)


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s if s != "" else None


def _clean_float(value: Any) -> float | None:
    s = _clean_str(value)
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _clean_int(value: Any) -> int | None:
    s = _clean_str(value)
    if s is None:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _clean_bool_int(value: Any) -> int | None:
    s = _clean_str(value)
    if s == "1":
        return 1
    if s == "0":
        return 0
    return None


@dataclass
class IngestionSummary:
    source: str
    started_at: str
    completed_at: str
    airports_ingested: int = 0
    runways_ingested: int = 0
    frequencies_ingested: int = 0
    navaids_ingested: int = 0
    countries_ingested: int = 0
    regions_ingested: int = 0
    duplicate_airports: int = 0
    missing_identifiers: int = 0
    invalid_coordinates: int = 0
    missing_runway_geometry: int = 0
    orphan_runways: int = 0
    notes: str | None = None


def ingest_ourairports(
    data_dir: Path | str | None = None,
    db_path: Path | str | None = None,
) -> IngestionSummary:
    """Ingest all available OurAirports CSV datasets idempotently into SQLite."""
    src_dir = Path(data_dir) if data_dir is not None else settings.airports_data_dir
    target_db = Path(db_path) if db_path is not None else DEFAULT_DB_PATH

    started_at = datetime.now(tz=timezone.utc).isoformat()
    summary = IngestionSummary(
        source="ourairports",
        started_at=started_at,
        completed_at=started_at,
    )

    conn = get_connection(target_db)
    try:
        init_schema(conn)
        timestamp = started_at

        # 1. Countries
        countries_csv = src_dir / "countries.csv"
        if countries_csv.exists():
            rows = []
            with countries_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    code = _clean_str(row.get("code"))
                    name = _clean_str(row.get("name"))
                    if not code or not name:
                        continue
                    rows.append(
                        (
                            code.upper(),
                            name,
                            _clean_str(row.get("continent")),
                            "ourairports",
                            timestamp,
                        )
                    )
            conn.executemany(
                """
                INSERT INTO countries (code, name, continent, source, last_updated)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    name=excluded.name,
                    continent=excluded.continent,
                    last_updated=excluded.last_updated
                """,
                rows,
            )
            summary.countries_ingested = len(rows)

        # 2. Regions
        regions_csv = src_dir / "regions.csv"
        if regions_csv.exists():
            rows = []
            with regions_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    code = _clean_str(row.get("code"))
                    name = _clean_str(row.get("name"))
                    if not code or not name:
                        continue
                    rows.append(
                        (
                            code.upper(),
                            _clean_str(row.get("local_code")),
                            name,
                            _clean_str(row.get("continent")),
                            (_clean_str(row.get("iso_country")) or "").upper() or None,
                            "ourairports",
                            timestamp,
                        )
                    )
            conn.executemany(
                """
                INSERT INTO regions (code, local_code, name, continent, iso_country, source, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    local_code=excluded.local_code,
                    name=excluded.name,
                    continent=excluded.continent,
                    iso_country=excluded.iso_country,
                    last_updated=excluded.last_updated
                """,
                rows,
            )
            summary.regions_ingested = len(rows)

        # 3. Airports (global, all airport types preserved)
        airports_csv = src_dir / "airports.csv"
        known_idents: set[str] = set()
        if airports_csv.exists():
            airport_rows = []
            with airports_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    ap_id = _clean_int(row.get("id"))
                    ident = _clean_str(row.get("ident"))
                    name = _clean_str(row.get("name"))
                    lat = _clean_float(row.get("latitude_deg"))
                    lon = _clean_float(row.get("longitude_deg"))

                    if ap_id is None or not ident or not name:
                        summary.missing_identifiers += 1
                        continue
                    ident_u = ident.upper()
                    if ident_u in known_idents:
                        summary.duplicate_airports += 1
                        continue
                    if lat is None or lon is None or not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                        summary.invalid_coordinates += 1
                        continue

                    known_idents.add(ident_u)
                    icao_code = (_clean_str(row.get("icao_code")) or "").upper() or None
                    iata_code = (_clean_str(row.get("iata_code")) or "").upper() or None
                    gps_code = (_clean_str(row.get("gps_code")) or "").upper() or None
                    # Preserve missing icao_code as null (do not invent)
                    airport_rows.append(
                        (
                            ap_id,
                            ident_u,
                            icao_code,
                            iata_code,
                            name,
                            _clean_str(row.get("type")),
                            lat,
                            lon,
                            _clean_float(row.get("elevation_ft")),
                            _clean_str(row.get("continent")),
                            (_clean_str(row.get("iso_country")) or "").upper() or None,
                            (_clean_str(row.get("iso_region")) or "").upper() or None,
                            _clean_str(row.get("municipality")),
                            _clean_str(row.get("scheduled_service")),
                            gps_code,
                            _clean_str(row.get("local_code")),
                            "ourairports",
                            timestamp,
                        )
                    )
            conn.executemany(
                """
                INSERT INTO airports (
                    id, ident, icao_code, iata_code, name, type,
                    latitude, longitude, elevation_ft, continent,
                    iso_country, iso_region, municipality, scheduled_service,
                    gps_code, local_code, source, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    ident=excluded.ident,
                    icao_code=excluded.icao_code,
                    iata_code=excluded.iata_code,
                    name=excluded.name,
                    type=excluded.type,
                    latitude=excluded.latitude,
                    longitude=excluded.longitude,
                    elevation_ft=excluded.elevation_ft,
                    continent=excluded.continent,
                    iso_country=excluded.iso_country,
                    iso_region=excluded.iso_region,
                    municipality=excluded.municipality,
                    scheduled_service=excluded.scheduled_service,
                    gps_code=excluded.gps_code,
                    local_code=excluded.local_code,
                    last_updated=excluded.last_updated
                """,
                airport_rows,
            )
            summary.airports_ingested = len(airport_rows)

        # 4. Runways (preserve missing endpoint coordinates as null)
        runways_csv = src_dir / "runways.csv"
        if runways_csv.exists():
            runway_rows = []
            with runways_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    r_id = _clean_int(row.get("id"))
                    airport_ident = (_clean_str(row.get("airport_ident")) or "").upper()
                    if r_id is None or not airport_ident:
                        continue
                    if airport_ident not in known_idents:
                        summary.orphan_runways += 1
                        continue

                    le_lat = _clean_float(row.get("le_latitude_deg"))
                    le_lon = _clean_float(row.get("le_longitude_deg"))
                    he_lat = _clean_float(row.get("he_latitude_deg"))
                    he_lon = _clean_float(row.get("he_longitude_deg"))

                    # Validate coordinate bounds if present; never fabricate
                    if (
                        le_lat is None
                        or le_lon is None
                        or he_lat is None
                        or he_lon is None
                        or not (-90 <= le_lat <= 90)
                        or not (-180 <= le_lon <= 180)
                        or not (-90 <= he_lat <= 90)
                        or not (-180 <= he_lon <= 180)
                    ):
                        summary.missing_runway_geometry += 1
                        # Null out invalid partial coords only if out of bounds
                        if le_lat is not None and not (-90 <= le_lat <= 90):
                            le_lat = None
                        if le_lon is not None and not (-180 <= le_lon <= 180):
                            le_lon = None
                        if he_lat is not None and not (-90 <= he_lat <= 90):
                            he_lat = None
                        if he_lon is not None and not (-180 <= he_lon <= 180):
                            he_lon = None

                    runway_rows.append(
                        (
                            r_id,
                            airport_ident,
                            _clean_float(row.get("length_ft")),
                            _clean_float(row.get("width_ft")),
                            _clean_str(row.get("surface")),
                            _clean_bool_int(row.get("lighted")),
                            _clean_bool_int(row.get("closed")),
                            _clean_str(row.get("le_ident")),
                            _clean_str(row.get("he_ident")),
                            le_lat,
                            le_lon,
                            he_lat,
                            he_lon,
                            "ourairports",
                            timestamp,
                        )
                    )
            conn.executemany(
                """
                INSERT INTO runways (
                    id, airport_ident, length_ft, width_ft, surface,
                    lighted, closed, low_end_ident, high_end_ident,
                    low_end_latitude, low_end_longitude,
                    high_end_latitude, high_end_longitude,
                    source, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    airport_ident=excluded.airport_ident,
                    length_ft=excluded.length_ft,
                    width_ft=excluded.width_ft,
                    surface=excluded.surface,
                    lighted=excluded.lighted,
                    closed=excluded.closed,
                    low_end_ident=excluded.low_end_ident,
                    high_end_ident=excluded.high_end_ident,
                    low_end_latitude=excluded.low_end_latitude,
                    low_end_longitude=excluded.low_end_longitude,
                    high_end_latitude=excluded.high_end_latitude,
                    high_end_longitude=excluded.high_end_longitude,
                    last_updated=excluded.last_updated
                """,
                runway_rows,
            )
            summary.runways_ingested = len(runway_rows)

        # 5. Airport frequencies
        freq_csv = src_dir / "airport-frequencies.csv"
        if freq_csv.exists():
            freq_rows = []
            with freq_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    f_id = _clean_int(row.get("id"))
                    airport_ident = (_clean_str(row.get("airport_ident")) or "").upper()
                    if f_id is None or not airport_ident or airport_ident not in known_idents:
                        continue
                    freq_rows.append(
                        (
                            f_id,
                            airport_ident,
                            _clean_str(row.get("type")),
                            _clean_str(row.get("description")),
                            _clean_float(row.get("frequency_mhz")),
                            "ourairports",
                            timestamp,
                        )
                    )
            conn.executemany(
                """
                INSERT INTO airport_frequencies (
                    id, airport_ident, type, description, frequency_mhz,
                    source, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    airport_ident=excluded.airport_ident,
                    type=excluded.type,
                    description=excluded.description,
                    frequency_mhz=excluded.frequency_mhz,
                    last_updated=excluded.last_updated
                """,
                freq_rows,
            )
            summary.frequencies_ingested = len(freq_rows)

        # 6. Navaids
        navaids_csv = src_dir / "navaids.csv"
        if navaids_csv.exists():
            nav_rows = []
            with navaids_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    n_id = _clean_int(row.get("id"))
                    if n_id is None:
                        continue
                    lat = _clean_float(row.get("latitude_deg"))
                    lon = _clean_float(row.get("longitude_deg"))
                    if lat is not None and not (-90 <= lat <= 90):
                        lat = None
                    if lon is not None and not (-180 <= lon <= 180):
                        lon = None
                    nav_rows.append(
                        (
                            n_id,
                            _clean_str(row.get("ident")),
                            _clean_str(row.get("name")),
                            _clean_str(row.get("type")),
                            lat,
                            lon,
                            _clean_float(row.get("frequency_khz")),
                            (_clean_str(row.get("associated_airport")) or "").upper() or None,
                            "ourairports",
                            timestamp,
                        )
                    )
            conn.executemany(
                """
                INSERT INTO navaids (
                    id, identifier, name, type, latitude, longitude,
                    frequency_khz, associated_airport, source, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    identifier=excluded.identifier,
                    name=excluded.name,
                    type=excluded.type,
                    latitude=excluded.latitude,
                    longitude=excluded.longitude,
                    frequency_khz=excluded.frequency_khz,
                    associated_airport=excluded.associated_airport,
                    last_updated=excluded.last_updated
                """,
                nav_rows,
            )
            summary.navaids_ingested = len(nav_rows)

        summary.completed_at = datetime.now(tz=timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO ingestion_runs (
                source, started_at, completed_at,
                airports_ingested, runways_ingested, frequencies_ingested,
                navaids_ingested, countries_ingested, regions_ingested,
                duplicate_airports, missing_identifiers, invalid_coordinates,
                missing_runway_geometry, orphan_runways, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                summary.source,
                summary.started_at,
                summary.completed_at,
                summary.airports_ingested,
                summary.runways_ingested,
                summary.frequencies_ingested,
                summary.navaids_ingested,
                summary.countries_ingested,
                summary.regions_ingested,
                summary.duplicate_airports,
                summary.missing_identifiers,
                summary.invalid_coordinates,
                summary.missing_runway_geometry,
                summary.orphan_runways,
                summary.notes,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    result = ingest_ourairports()
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
