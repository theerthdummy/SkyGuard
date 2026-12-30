"""SQLite-backed global airport and runway query repository."""

import math
from pathlib import Path
from typing import Any

from app.aviation.airport_repository import haversine_nm
from app.database.connection import DEFAULT_DB_PATH, get_connection
from app.models.airport import (
    AirportDatasetStatsResponse,
    AirportDetailResponse,
    AirportFrequencyDetail,
    AirportMapResponse,
    AirportPageResponse,
    AirportRunwaysResponse,
    AirportStatistics,
    AirportSummary,
    NavaidDetail,
    NearbyAirportsResponse,
    RunwayDetail,
)

FT_TO_M = 0.3048

# Recognized paved surface substrings (conservative classification)
PAVED_SURFACE_TOKENS = (
    "ASP",
    "ASPH",
    "BIT",
    "CON",
    "CONC",
    "PEM",
    "PAV",
    "TAR",
    "MAC",
    "BRICK",
)


def classify_paved(surface: str | None) -> bool | None:
    if not surface or not surface.strip():
        return None
    s = surface.strip().upper()
    if s in ("UNK", "UNKNOWN", "N/A"):
        return None
    if any(tok in s for tok in PAVED_SURFACE_TOKENS):
        return True
    return False


def _row_to_runway(row: Any) -> RunwayDetail:
    le_lat = row["low_end_latitude"]
    le_lon = row["low_end_longitude"]
    he_lat = row["high_end_latitude"]
    he_lon = row["high_end_longitude"]
    has_geom = all(v is not None for v in (le_lat, le_lon, he_lat, he_lon))

    geometry = (
        {
            "type": "LineString",
            "coordinates": [
                [le_lon, le_lat],
                [he_lon, he_lat],
            ],
        }
        if has_geom
        else None
    )

    length_ft = row["length_ft"]
    width_ft = row["width_ft"]

    return RunwayDetail(
        id=row["id"],
        airport_ident=row["airport_ident"],
        length_ft=length_ft,
        length_m=round(length_ft * FT_TO_M, 1) if length_ft is not None else None,
        width_ft=width_ft,
        width_m=round(width_ft * FT_TO_M, 1) if width_ft is not None else None,
        surface=row["surface"],
        is_paved=classify_paved(row["surface"]),
        lighted=bool(row["lighted"]) if row["lighted"] is not None else None,
        closed=bool(row["closed"]) if row["closed"] is not None else None,
        low_end_ident=row["low_end_ident"],
        high_end_ident=row["high_end_ident"],
        low_end_latitude=le_lat,
        low_end_longitude=le_lon,
        high_end_latitude=he_lat,
        high_end_longitude=he_lon,
        has_geometry=has_geom,
        geometry=geometry,
        source=row["source"],
        last_updated=row["last_updated"],
    )


def _row_to_airport(row: Any) -> AirportSummary:
    return AirportSummary(
        id=row["id"],
        ident=row["ident"],
        icao_code=row["icao_code"],
        iata_code=row["iata_code"],
        name=row["name"],
        type=row["type"],
        latitude=row["latitude"],
        longitude=row["longitude"],
        elevation_ft=row["elevation_ft"],
        continent=row["continent"],
        iso_country=row["iso_country"],
        iso_region=row["iso_region"],
        municipality=row["municipality"],
        scheduled_service=row["scheduled_service"],
        gps_code=row["gps_code"],
        local_code=row["local_code"],
        source=row["source"],
        last_updated=row["last_updated"],
    )


def compute_statistics(
    airport: AirportSummary,
    runways: list[RunwayDetail],
    freq_count: int,
    navaid_count: int,
) -> AirportStatistics:
    open_r = 0
    closed_r = 0
    unk_status = 0
    with_geom = 0
    miss_geom = 0
    paved = 0
    unpaved = 0
    unk_surf = 0
    lighted = 0
    unlighted = 0
    unk_light = 0
    lengths: list[float] = []
    surfaces: dict[str, int] = {}

    for r in runways:
        if r.closed is True:
            closed_r += 1
        elif r.closed is False:
            open_r += 1
        else:
            unk_status += 1

        if r.has_geometry:
            with_geom += 1
        else:
            miss_geom += 1

        if r.is_paved is True:
            paved += 1
        elif r.is_paved is False:
            unpaved += 1
        else:
            unk_surf += 1

        surf_key = (r.surface or "UNKNOWN").strip().upper() or "UNKNOWN"
        surfaces[surf_key] = surfaces.get(surf_key, 0) + 1

        if r.lighted is True:
            lighted += 1
        elif r.lighted is False:
            unlighted += 1
        else:
            unk_light += 1

        if r.length_ft is not None and r.length_ft > 0:
            lengths.append(r.length_ft)

    # Infrastructure completeness score (0-100%) based purely on available fields
    checks = [
        airport.icao_code is not None,
        airport.elevation_ft is not None,
        len(runways) > 0,
        with_geom > 0,
        freq_count > 0,
        navaid_count > 0,
    ]
    completeness = round((sum(1 for c in checks if c) / len(checks)) * 100.0, 1)

    return AirportStatistics(
        airport_ident=airport.ident,
        total_runways=len(runways),
        open_runways=open_r,
        closed_runways=closed_r,
        unknown_status_runways=unk_status,
        runways_with_geometry=with_geom,
        runways_missing_geometry=miss_geom,
        longest_runway_ft=max(lengths) if lengths else None,
        shortest_runway_ft=min(lengths) if lengths else None,
        paved_runways=paved,
        unpaved_runways=unpaved,
        unknown_surface_runways=unk_surf,
        surface_distribution=dict(sorted(surfaces.items(), key=lambda x: -x[1])),
        lighted_runways=lighted,
        unlighted_runways=unlighted,
        unknown_lighting_runways=unk_light,
        elevation_ft=airport.elevation_ft,
        frequency_count=freq_count,
        associated_navaid_count=navaid_count,
        infrastructure_completeness_pct=completeness,
    )


def _wrap_lon(lon: float) -> float:
    """Wrap any longitude into [-180, 180]."""
    while lon < -180.0:
        lon += 360.0
    while lon > 180.0:
        lon -= 360.0
    return lon


def _classify_tier(airport_type: str | None, scheduled_service: str | None) -> str:
    """Deterministic display tier using only OurAirports metadata."""
    t = (airport_type or "").strip().lower()
    if t == "large_airport":
        return "major"
    if t == "medium_airport":
        return "medium"
    if t == "small_airport":
        return "medium" if (scheduled_service or "").lower() == "yes" else "small"
    return "other"


class AirportDBRepository:
    """High-performance SQLite repository for global airport intelligence."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        from app.aviation.cache import TTLCache
        self._map_cache = TTLCache(default_ttl=30)

    def _connect(self):
        return get_connection(self.db_path)

    def coverage_report(self) -> dict[str, Any]:
        """Return counts grouped by continent, airport type, and top countries."""
        if not self.is_available:
            return {"loaded": False}
        conn = self._connect()
        try:
            by_continent = {
                r[0]: r[1]
                for r in conn.execute(
                    "SELECT COALESCE(continent, 'UNKNOWN'), COUNT(*) FROM airports GROUP BY continent ORDER BY 2 DESC"
                )
            }
            by_type = {
                r[0]: r[1]
                for r in conn.execute(
                    "SELECT COALESCE(type, 'unknown'), COUNT(*) FROM airports GROUP BY type ORDER BY 2 DESC"
                )
            }
            top_countries = [
                {"country": r[0], "count": r[1]}
                for r in conn.execute(
                    "SELECT COALESCE(iso_country, 'UNKNOWN'), COUNT(*) FROM airports GROUP BY iso_country ORDER BY 2 DESC LIMIT 25"
                )
            ]
            total_countries = conn.execute(
                "SELECT COUNT(DISTINCT iso_country) FROM airports"
            ).fetchone()[0]
            return {
                "loaded": True,
                "total_airports": sum(by_continent.values()),
                "total_countries": total_countries,
                "by_continent": by_continent,
                "by_type": by_type,
                "top_countries": top_countries,
            }
        finally:
            conn.close()

    @property
    def is_available(self) -> bool:
        return self.db_path.exists()

    def _last_ingestion(self, conn) -> str | None:
        row = conn.execute(
            "SELECT completed_at FROM ingestion_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row["completed_at"] if row else None

    def dataset_stats(self) -> AirportDatasetStatsResponse:
        if not self.is_available:
            return AirportDatasetStatsResponse(loaded=False)
        conn = self._connect()
        try:
            airports_count = conn.execute("SELECT COUNT(*) FROM airports").fetchone()[0]
            runways_count = conn.execute("SELECT COUNT(*) FROM runways").fetchone()[0]
            freq_count = conn.execute("SELECT COUNT(*) FROM airport_frequencies").fetchone()[0]
            nav_count = conn.execute("SELECT COUNT(*) FROM navaids").fetchone()[0]
            countries_count = conn.execute("SELECT COUNT(*) FROM countries").fetchone()[0]
            regions_count = conn.execute("SELECT COUNT(*) FROM regions").fetchone()[0]
            miss_geom = conn.execute(
                """
                SELECT COUNT(*) FROM runways
                WHERE low_end_latitude IS NULL OR low_end_longitude IS NULL
                   OR high_end_latitude IS NULL OR high_end_longitude IS NULL
                """
            ).fetchone()[0]
            last_run_row = conn.execute(
                "SELECT * FROM ingestion_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return AirportDatasetStatsResponse(
                loaded=airports_count > 0,
                last_ingestion_at=last_run_row["completed_at"] if last_run_row else None,
                airports_count=airports_count,
                runways_count=runways_count,
                frequencies_count=freq_count,
                navaids_count=nav_count,
                runways_missing_geometry=miss_geom,
                countries_count=countries_count,
                regions_count=regions_count,
                last_run=dict(last_run_row) if last_run_row else None,
            )
        finally:
            conn.close()

    def search_airports(
        self,
        q: str | None = None,
        country: str | None = None,
        airport_type: str | None = None,
        lamin: float | None = None,
        lomin: float | None = None,
        lamax: float | None = None,
        lomax: float | None = None,
        min_runway_ft: float | None = None,
        paved_only: bool | None = None,
        open_only: bool | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> AirportPageResponse:
        if not self.is_available:
            return AirportPageResponse(page=page, page_size=page_size)

        clauses: list[str] = []
        params: list[Any] = []

        if q and q.strip():
            like = f"%{q.strip().upper()}%"
            clauses.append(
                "(UPPER(a.ident) LIKE ? OR UPPER(COALESCE(a.icao_code,'')) LIKE ? "
                "OR UPPER(COALESCE(a.iata_code,'')) LIKE ? OR UPPER(a.name) LIKE ? "
                "OR UPPER(COALESCE(a.municipality,'')) LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        if country and country.strip():
            clauses.append("a.iso_country = ?")
            params.append(country.strip().upper())

        if airport_type and airport_type.strip():
            types = [t.strip() for t in airport_type.split(",") if t.strip()]
            if types:
                placeholders = ",".join("?" for _ in types)
                clauses.append(f"a.type IN ({placeholders})")
                params.extend(types)

        if all(v is not None for v in (lamin, lomin, lamax, lomax)):
            clauses.append("a.latitude BETWEEN ? AND ? AND a.longitude BETWEEN ? AND ?")
            params.extend([lamin, lamax, lomin, lomax])

        if min_runway_ft is not None and min_runway_ft > 0:
            clauses.append(
                "EXISTS (SELECT 1 FROM runways r WHERE r.airport_ident = a.ident AND r.length_ft >= ?)"
            )
            params.append(min_runway_ft)

        if paved_only is True:
            clauses.append(
                "EXISTS (SELECT 1 FROM runways r WHERE r.airport_ident = a.ident AND ("
                "UPPER(COALESCE(r.surface,'')) LIKE '%ASP%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%CON%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%BIT%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%PAV%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%TAR%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%PEM%'))"
            )

        if open_only is True:
            clauses.append(
                "EXISTS (SELECT 1 FROM runways r WHERE r.airport_ident = a.ident AND r.closed = 0)"
            )

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        offset = (page - 1) * page_size

        conn = self._connect()
        try:
            total = conn.execute(
                f"SELECT COUNT(*) FROM airports a {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT a.* FROM airports a
                {where_sql}
                ORDER BY
                    CASE a.type
                        WHEN 'large_airport' THEN 1
                        WHEN 'medium_airport' THEN 2
                        WHEN 'small_airport' THEN 3
                        ELSE 4
                    END,
                    a.name ASC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
            items = [_row_to_airport(r) for r in rows]
            total_pages = math.ceil(total / page_size) if total > 0 else 0
            return AirportPageResponse(
                items=items,
                total=total,
                page=page,
                page_size=page_size,
                total_pages=total_pages,
                last_ingestion_at=self._last_ingestion(conn),
            )
        finally:
            conn.close()

    def _find_airport_row(self, conn, ident: str):
        code = ident.strip().upper()
        return conn.execute(
            """
            SELECT * FROM airports
            WHERE ident = ? OR icao_code = ? OR iata_code = ?
            ORDER BY CASE WHEN ident = ? THEN 0 WHEN icao_code = ? THEN 1 ELSE 2 END
            LIMIT 1
            """,
            (code, code, code, code, code),
        ).fetchone()

    def get_airport_detail(self, ident: str) -> AirportDetailResponse | None:
        if not self.is_available:
            return None
        conn = self._connect()
        try:
            row = self._find_airport_row(conn, ident)
            if row is None:
                return None

            airport = _row_to_airport(row)
            runway_rows = conn.execute(
                "SELECT * FROM runways WHERE airport_ident = ? ORDER BY COALESCE(length_ft, 0) DESC",
                (airport.ident,),
            ).fetchall()
            runways = [_row_to_runway(r) for r in runway_rows]

            freq_rows = conn.execute(
                "SELECT * FROM airport_frequencies WHERE airport_ident = ? ORDER BY type, frequency_mhz",
                (airport.ident,),
            ).fetchall()
            frequencies = [
                AirportFrequencyDetail(
                    id=r["id"],
                    airport_ident=r["airport_ident"],
                    type=r["type"],
                    description=r["description"],
                    frequency_mhz=r["frequency_mhz"],
                    source=r["source"],
                )
                for r in freq_rows
            ]

            nav_rows = conn.execute(
                "SELECT * FROM navaids WHERE associated_airport = ? ORDER BY type, identifier",
                (airport.ident,),
            ).fetchall()
            navaids = [
                NavaidDetail(
                    id=r["id"],
                    identifier=r["identifier"],
                    name=r["name"],
                    type=r["type"],
                    latitude=r["latitude"],
                    longitude=r["longitude"],
                    frequency_khz=r["frequency_khz"],
                    associated_airport=r["associated_airport"],
                    distance_nm=(
                        haversine_nm(
                            airport.latitude,
                            airport.longitude,
                            r["latitude"],
                            r["longitude"],
                        )
                        if r["latitude"] is not None and r["longitude"] is not None
                        else None
                    ),
                    source=r["source"],
                )
                for r in nav_rows
            ]

            country_name = None
            if airport.iso_country:
                crow = conn.execute(
                    "SELECT name FROM countries WHERE code = ?", (airport.iso_country,)
                ).fetchone()
                country_name = crow["name"] if crow else None

            region_name = None
            if airport.iso_region:
                rrow = conn.execute(
                    "SELECT name FROM regions WHERE code = ?", (airport.iso_region,)
                ).fetchone()
                region_name = rrow["name"] if rrow else None

            stats = compute_statistics(airport, runways, len(frequencies), len(navaids))
            return AirportDetailResponse(
                airport=airport,
                country_name=country_name,
                region_name=region_name,
                runways=runways,
                frequencies=frequencies,
                navaids=navaids,
                statistics=stats,
                last_ingestion_at=self._last_ingestion(conn),
            )
        finally:
            conn.close()

    def get_runways(self, ident: str) -> AirportRunwaysResponse | None:
        if not self.is_available:
            return None
        conn = self._connect()
        try:
            row = self._find_airport_row(conn, ident)
            if row is None:
                return None
            rrows = conn.execute(
                "SELECT * FROM runways WHERE airport_ident = ? ORDER BY COALESCE(length_ft, 0) DESC",
                (row["ident"],),
            ).fetchall()
            runways = [_row_to_runway(r) for r in rrows]
            return AirportRunwaysResponse(
                airport_ident=row["ident"],
                runways=runways,
                count=len(runways),
            )
        finally:
            conn.close()

    def get_statistics(self, ident: str) -> AirportStatistics | None:
        detail = self.get_airport_detail(ident)
        return detail.statistics if detail else None

    def find_nearby(
        self,
        lat: float,
        lon: float,
        radius_nm: float = 150.0,
        airport_type: str | None = None,
        limit: int = 30,
    ) -> NearbyAirportsResponse:
        if not self.is_available:
            return NearbyAirportsResponse(
                latitude=lat, longitude=lon, radius_nm=radius_nm
            )

        # Bounding box prefilter (1 deg lat ≈ 60 NM)
        lat_delta = radius_nm / 60.0
        cos_lat = max(math.cos(math.radians(lat)), 0.1)
        lon_delta = radius_nm / (60.0 * cos_lat)

        clauses = ["latitude BETWEEN ? AND ?", "longitude BETWEEN ? AND ?"]
        params: list[Any] = [
            lat - lat_delta,
            lat + lat_delta,
            lon - lon_delta,
            lon + lon_delta,
        ]
        if airport_type and airport_type.strip():
            types = [t.strip() for t in airport_type.split(",") if t.strip()]
            if types:
                placeholders = ",".join("?" for _ in types)
                clauses.append(f"type IN ({placeholders})")
                params.extend(types)

        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM airports WHERE {' AND '.join(clauses)}", params
            ).fetchall()
            matches: list[AirportSummary] = []
            for r in rows:
                d = haversine_nm(lat, lon, r["latitude"], r["longitude"])
                if d <= radius_nm:
                    ap = _row_to_airport(r)
                    ap.distance_nm = d
                    matches.append(ap)
            matches.sort(key=lambda a: a.distance_nm or 0.0)
            selected = matches[:limit]
            return NearbyAirportsResponse(
                latitude=lat,
                longitude=lon,
                radius_nm=radius_nm,
                items=selected,
                count=len(selected),
            )
        finally:
            conn.close()

    def get_map_viewport(
        self,
        lamin: float,
        lomin: float,
        lamax: float,
        lomax: float,
        zoom: float,
        country: str | None = None,
        airport_type: str | None = None,
        min_runway_ft: float | None = None,
        paved_only: bool | None = None,
        open_only: bool | None = None,
        limit: int = 2500,
    ) -> AirportMapResponse:
        if not self.is_available:
            return AirportMapResponse(
                mode="airports",
                zoom=zoom,
                total_in_viewport=0,
                airports_geojson={"type": "FeatureCollection", "features": []},
            )

        # Clamp latitudes and safely handle wrapped / antimeridian longitudes
        south = max(-90.0, min(90.0, min(lamin, lamax)))
        north = max(-90.0, min(90.0, max(lamin, lamax)))
        full_globe_lon = (lomax - lomin) >= 359.0

        cache_key = (
            f"map:{round(south, 1)}:{round(north, 1)}:{round(lomin, 1)}:{round(lomax, 1)}:"
            f"{round(zoom, 1)}:{country}:{airport_type}:{min_runway_ft}:{paved_only}:{open_only}:{limit}"
        )
        cached = self._map_cache.get(cache_key)
        if cached is not None:
            return cached

        clauses = ["a.latitude BETWEEN ? AND ?"]
        params: list[Any] = [south, north]

        if not full_globe_lon:
            west = _wrap_lon(lomin)
            east = _wrap_lon(lomax)
            if west <= east:
                clauses.append("a.longitude BETWEEN ? AND ?")
                params.extend([west, east])
            else:
                # Antimeridian-crossing viewport (e.g., 170°E to -170°W)
                clauses.append("(a.longitude >= ? OR a.longitude <= ?)")
                params.extend([west, east])

        if country and country.strip():
            clauses.append("a.iso_country = ?")
            params.append(country.strip().upper())

        user_types: list[str] = []
        if airport_type and airport_type.strip():
            user_types = [t.strip() for t in airport_type.split(",") if t.strip()]
            if user_types:
                placeholders = ",".join("?" for _ in user_types)
                clauses.append(f"a.type IN ({placeholders})")
                params.extend(user_types)

        if min_runway_ft is not None and min_runway_ft > 0:
            clauses.append(
                "EXISTS (SELECT 1 FROM runways r WHERE r.airport_ident = a.ident AND r.length_ft >= ?)"
            )
            params.append(min_runway_ft)

        if paved_only is True:
            clauses.append(
                "EXISTS (SELECT 1 FROM runways r WHERE r.airport_ident = a.ident AND ("
                "UPPER(COALESCE(r.surface,'')) LIKE '%ASP%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%CON%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%BIT%' OR "
                "UPPER(COALESCE(r.surface,'')) LIKE '%PAV%'))"
            )

        if open_only is True:
            clauses.append(
                "EXISTS (SELECT 1 FROM runways r WHERE r.airport_ident = a.ident AND r.closed = 0)"
            )

        where_sql = " AND ".join(clauses)
        conn = self._connect()
        try:
            total = conn.execute(
                f"SELECT COUNT(*) FROM airports a WHERE {where_sql}", params
            ).fetchone()[0]

            # Zoom-dependent display tier (never removes rows from underlying DB).
            # Always keep all large_airport (1,170) and medium_airport (4,116) records uncapped.
            if zoom < 3.0:
                visible_filter = "AND a.type = 'large_airport'"
            elif zoom < 5.0:
                visible_filter = "AND a.type IN ('large_airport', 'medium_airport')"
            elif zoom < 8.0:
                visible_filter = "AND a.type IN ('large_airport', 'medium_airport', 'small_airport')"
            else:
                visible_filter = ""

            # If user explicitly filtered by airport type, don't suppress their selection
            if user_types:
                visible_filter = ""

            features: list[dict[str, Any]] = []
            rows = conn.execute(
                f"""
                SELECT a.* FROM airports a
                WHERE {where_sql} {visible_filter}
                ORDER BY
                    CASE a.type
                        WHEN 'large_airport' THEN 1
                        WHEN 'medium_airport' THEN 2
                        WHEN 'small_airport' THEN 3
                        WHEN 'seaplane_base' THEN 4
                        WHEN 'heliport' THEN 5
                        ELSE 6
                    END
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()

            for r in rows:
                code_label = r["iata_code"] or r["icao_code"] or r["ident"]
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [r["longitude"], r["latitude"]],
                        },
                        "properties": {
                            "feature_type": "airport",
                            "ident": r["ident"],
                            "icao_code": r["icao_code"],
                            "iata_code": r["iata_code"],
                            "code_label": code_label,
                            "name": r["name"],
                            "type": r["type"],
                            "tier": _classify_tier(r["type"], r["scheduled_service"]),
                            "iso_country": r["iso_country"],
                            "elevation_ft": r["elevation_ft"],
                        },
                    }
                )

            # Local & airport view (zoom >= 10.0): real runway centerlines
            runways_geojson = None
            if zoom >= 10.0 and rows:
                idents = [r["ident"] for r in rows[:250]]
                placeholders = ",".join("?" for _ in idents)
                rrows = conn.execute(
                    f"""
                    SELECT * FROM runways
                    WHERE airport_ident IN ({placeholders})
                      AND low_end_latitude IS NOT NULL
                      AND low_end_longitude IS NOT NULL
                      AND high_end_latitude IS NOT NULL
                      AND high_end_longitude IS NOT NULL
                    """,
                    idents,
                ).fetchall()
                r_features = [
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [
                                [r["low_end_longitude"], r["low_end_latitude"]],
                                [r["high_end_longitude"], r["high_end_latitude"]],
                            ],
                        },
                        "properties": {
                            "id": r["id"],
                            "airport_ident": r["airport_ident"],
                            "designator": f"{r['low_end_ident'] or '?'}/{r['high_end_ident'] or '?'}",
                            "length_ft": r["length_ft"],
                            "width_ft": r["width_ft"],
                            "surface": r["surface"],
                            "closed": bool(r["closed"]) if r["closed"] is not None else False,
                            "lighted": bool(r["lighted"]) if r["lighted"] is not None else False,
                            "source": r["source"],
                        },
                    }
                    for r in rrows
                ]
                runways_geojson = {"type": "FeatureCollection", "features": r_features}

            result = AirportMapResponse(
                mode="airports",
                zoom=zoom,
                total_in_viewport=total,
                airports_geojson={"type": "FeatureCollection", "features": features},
                runways_geojson=runways_geojson,
                last_ingestion_at=self._last_ingestion(conn),
            )
            self._map_cache.set(cache_key, result)
            return result
        finally:
            conn.close()
