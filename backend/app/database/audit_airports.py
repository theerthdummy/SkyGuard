"""Exhaustive global airport audit comparing OurAirports CSV to SQLite DB & API eligibility.

Produces:
  - docs/airport_audit_report.json
  - docs/airport_audit_by_country.csv
  - docs/airport_audit_summary.md

Usage:
    cd backend
    .\\.venv\\Scripts\\python.exe -m app.database.audit_airports
"""

import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT, settings
from app.database.airport_db_repository import AirportDBRepository
from app.database.connection import DEFAULT_DB_PATH, get_connection


def _safe_float(val: str | None) -> float | None:
    if val is None or val.strip() == "":
        return None
    try:
        return float(val.strip())
    except ValueError:
        return None


def run_audit(
    data_dir: Path | None = None,
    db_path: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    src_dir = Path(data_dir) if data_dir else settings.airports_data_dir
    target_db = Path(db_path) if db_path else DEFAULT_DB_PATH
    output_dir = Path(out_dir) if out_dir else (PROJECT_ROOT / "docs")
    output_dir.mkdir(parents=True, exist_ok=True)

    airports_csv = src_dir / "airports.csv"
    if not airports_csv.exists():
        raise FileNotFoundError(f"Source CSV not found: {airports_csv}")

    # 1. Read EVERY record from OurAirports source CSV
    source_total = 0
    source_valid = 0
    rejected_missing_id = 0
    rejected_duplicate = 0
    rejected_invalid_coord = 0
    seen_idents: set[str] = set()

    src_by_country: dict[str, int] = defaultdict(int)
    src_valid_by_country: dict[str, int] = defaultdict(int)
    src_by_continent: dict[str, int] = defaultdict(int)
    src_by_type: dict[str, int] = defaultdict(int)
    source_idents: set[str] = set()
    country_names: dict[str, str] = {}

    countries_csv = src_dir / "countries.csv"
    if countries_csv.exists():
        with countries_csv.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                code = (row.get("code") or "").strip().upper()
                name = (row.get("name") or "").strip()
                if code and name:
                    country_names[code] = name

    with airports_csv.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            source_total += 1
            cc = (row.get("iso_country") or "").strip().upper() or "UNKNOWN"
            cont = (row.get("continent") or "").strip().upper() or "UNKNOWN"
            atype = (row.get("type") or "").strip().lower() or "unknown"
            ident = (row.get("ident") or "").strip().upper()
            name = (row.get("name") or "").strip()
            ap_id = (row.get("id") or "").strip()
            lat = _safe_float(row.get("latitude_deg"))
            lon = _safe_float(row.get("longitude_deg"))

            src_by_country[cc] += 1
            src_by_continent[cont] += 1
            src_by_type[atype] += 1

            if not ap_id or not ident or not name:
                rejected_missing_id += 1
                continue
            if ident in seen_idents:
                rejected_duplicate += 1
                continue
            if (
                lat is None
                or lon is None
                or not (-90.0 <= lat <= 90.0)
                or not (-180.0 <= lon <= 180.0)
            ):
                rejected_invalid_coord += 1
                continue

            seen_idents.add(ident)
            source_idents.add(ident)
            source_valid += 1
            src_valid_by_country[cc] += 1

    # 2. Read EVERY record from SQLite DB
    conn = get_connection(target_db)
    try:
        db_by_country: dict[str, int] = defaultdict(int)
        db_valid_coord_by_country: dict[str, int] = defaultdict(int)
        db_by_continent: dict[str, int] = defaultdict(int)
        db_by_type: dict[str, int] = defaultdict(int)
        db_idents: set[str] = set()
        db_total = 0
        db_invalid_coord = 0

        cur = conn.execute(
            "SELECT ident, iso_country, continent, type, latitude, longitude FROM airports"
        )
        for row in cur:
            db_total += 1
            ident = (row["ident"] or "").upper()
            cc = (row["iso_country"] or "").upper() or "UNKNOWN"
            cont = (row["continent"] or "").upper() or "UNKNOWN"
            atype = (row["type"] or "").lower() or "unknown"
            lat = row["latitude"]
            lon = row["longitude"]
            db_idents.add(ident)
            db_by_country[cc] += 1
            db_by_continent[cont] += 1
            db_by_type[atype] += 1
            if (
                lat is not None
                and lon is not None
                and -90.0 <= lat <= 90.0
                and -180.0 <= lon <= 180.0
            ):
                db_valid_coord_by_country[cc] += 1
            else:
                db_invalid_coord += 1

        runways_total = conn.execute("SELECT COUNT(*) FROM runways").fetchone()[0]
        runways_with_geom = conn.execute(
            """
            SELECT COUNT(*) FROM runways
            WHERE low_end_latitude IS NOT NULL AND low_end_longitude IS NOT NULL
              AND high_end_latitude IS NOT NULL AND high_end_longitude IS NOT NULL
            """
        ).fetchone()[0]
    finally:
        conn.close()

    missing_in_db = sorted(source_idents - db_idents)
    extra_in_db = sorted(db_idents - source_idents)

    # 3. Verify API GeoJSON eligibility across all 6 inhabited continents + AN
    repo = AirportDBRepository(db_path=target_db)
    world_res = repo.get_map_viewport(-90, -180, 90, 180, zoom=2.0, limit=5000)
    world_large_features = [
        f
        for f in world_res.airports_geojson["features"]
        if f["properties"].get("feature_type") == "airport"
        and f["properties"].get("type") == "large_airport"
    ]

    # 4. Build country-by-country table
    all_countries = sorted(set(src_by_country) | set(db_by_country))
    country_rows: list[dict[str, Any]] = []
    discrepancy_countries = 0
    for cc in all_countries:
        src_c = src_by_country.get(cc, 0)
        src_v = src_valid_by_country.get(cc, 0)
        db_c = db_by_country.get(cc, 0)
        db_v = db_valid_coord_by_country.get(cc, 0)
        missing = src_v - db_c
        if missing != 0 or db_v != db_c:
            discrepancy_countries += 1
        country_rows.append(
            {
                "iso_country": cc,
                "country_name": country_names.get(cc, cc),
                "source_count": src_c,
                "source_valid_count": src_v,
                "db_count": db_c,
                "valid_coord_count": db_v,
                "render_eligible_count": db_v,
                "missing_count": missing,
            }
        )

    continent_summary: list[dict[str, Any]] = []
    for cont in sorted(set(src_by_continent) | set(db_by_continent)):
        continent_summary.append(
            {
                "continent": cont,
                "source_count": src_by_continent.get(cont, 0),
                "db_count": db_by_continent.get(cont, 0),
                "discrepancy": src_by_continent.get(cont, 0) - db_by_continent.get(cont, 0),
            }
        )

    timestamp = datetime.now(tz=timezone.utc).isoformat()
    report: dict[str, Any] = {
        "generated_at": timestamp,
        "source_file": str(airports_csv),
        "database_file": str(target_db),
        "totals": {
            "source_total_records": source_total,
            "source_valid_records": source_valid,
            "db_total_records": db_total,
            "rejected_missing_id": rejected_missing_id,
            "rejected_duplicate": rejected_duplicate,
            "rejected_invalid_coord": rejected_invalid_coord,
            "db_invalid_coordinates": db_invalid_coord,
            "missing_in_db_count": len(missing_in_db),
            "extra_in_db_count": len(extra_in_db),
            "runways_total": runways_total,
            "runways_with_geometry": runways_with_geom,
            "runways_missing_geometry": runways_total - runways_with_geom,
            "world_zoom_large_airports_eligible": len(world_large_features),
            "world_zoom_large_airports_in_db": db_by_type.get("large_airport", 0),
            "discrepancy_countries": discrepancy_countries,
        },
        "by_continent": continent_summary,
        "by_type": dict(sorted(db_by_type.items(), key=lambda x: -x[1])),
        "missing_idents_sample": missing_in_db[:50],
        "unresolved_discrepancies": len(missing_in_db) + db_invalid_coord,
    }

    # Write JSON report
    json_path = output_dir / "airport_audit_report.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Write country-by-country CSV
    csv_path = output_dir / "airport_audit_by_country.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "iso_country",
                "country_name",
                "source_count",
                "source_valid_count",
                "db_count",
                "valid_coord_count",
                "render_eligible_count",
                "missing_count",
            ],
        )
        writer.writeheader()
        writer.writerows(country_rows)

    # Write Markdown summary
    md_lines = [
        "# SkyGuard Global Airport Audit Report",
        "",
        f"Generated: `{timestamp}`",
        "",
        "## Totals",
        f"- Source records: **{source_total:,}**",
        f"- Source valid records: **{source_valid:,}**",
        f"- Database records: **{db_total:,}**",
        f"- Rejected (missing ID/name): **{rejected_missing_id:,}**",
        f"- Rejected (duplicates): **{rejected_duplicate:,}**",
        f"- Rejected (invalid coords): **{rejected_invalid_coord:,}**",
        f"- Missing in DB: **{len(missing_in_db):,}**",
        f"- Runways total: **{runways_total:,}** ({runways_with_geom:,} with geometry, {runways_total - runways_with_geom:,} missing endpoints)",
        f"- World-zoom large airports eligible: **{len(world_large_features):,}** / **{db_by_type.get('large_airport', 0):,}**",
        f"- Countries audited: **{len(country_rows)}** (discrepancies: **{discrepancy_countries}**)",
        "",
        "## Coverage by Continent",
        "| Continent | Source | Database | Discrepancy |",
        "| --- | ---: | ---: | ---: |",
    ]
    for c in continent_summary:
        md_lines.append(
            f"| {c['continent']} | {c['source_count']:,} | {c['db_count']:,} | {c['discrepancy']:,} |"
        )
    md_lines.extend(["", "## Coverage by Airport Type", "| Type | Count |", "| --- | ---: |"])
    for k, v in report["by_type"].items():
        md_lines.append(f"| `{k}` | {v:,} |")

    md_path = output_dir / "airport_audit_summary.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return report


def main() -> None:
    report = run_audit()
    print(json.dumps(report["totals"], indent=2))
    if report["unresolved_discrepancies"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
