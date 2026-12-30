"""OpenSky Network Trino historical data provider abstraction (Phase 10E).

Completely isolated from the live OpenSky REST traffic client. Credentials stay
strictly server-side via environment variables and are never returned to clients.
"""

import hashlib
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings
from app.historical.models import HistoricalQueryRequest
from app.models.replay import AircraftTrackPoint, TrackDataOrigin

M_TO_FT = 3.28084
MPS_TO_KTS = 1.943844
MPS_TO_FPM = 196.8504


def compute_query_hash(req: HistoricalQueryRequest) -> str:
    raw = (
        f"{(req.icao24 or '').strip().lower()}|"
        f"{(req.callsign or '').strip().upper()}|"
        f"{req.start_utc.isoformat()}|{req.end_utc.isoformat()}|{req.limit}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def format_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}m {int(seconds % 60)}s"
    if seconds < 86400:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        return f"{h}h {m}m"
    d = int(seconds // 86400)
    h = int((seconds % 86400) // 3600)
    return f"{d}d {h}h"


def build_trino_sql(req: HistoricalQueryRequest, catalog: str, schema: str) -> str:
    """Build partitioned Trino SQL preview targeting state_vectors_data4."""
    clauses = [
        f"time >= {int(req.start_utc.timestamp())}",
        f"time <= {int(req.end_utc.timestamp())}",
        f"hour >= {int(req.start_utc.timestamp() // 3600) * 3600}",
        f"hour <= {int(req.end_utc.timestamp() // 3600) * 3600}",
    ]
    if req.icao24 and req.icao24.strip():
        clean = req.icao24.strip().lower().replace("'", "")
        clauses.append(f"icao24 = '{clean}'")
    if req.callsign and req.callsign.strip():
        cs = req.callsign.strip().upper().replace("'", "")
        clauses.append(f"TRIM(callsign) = '{cs}'")
    where = " AND ".join(clauses)
    return (
        f"SELECT time, icao24, callsign, lat, lon, baroaltitude, geoaltitude, "
        f"velocity, heading, vertrate, onground, squawk "
        f"FROM {catalog}.{schema}.state_vectors_data4 "
        f"WHERE {where} ORDER BY time ASC LIMIT {req.limit}"
    )


def normalize_historical_row(row: dict[str, Any]) -> AircraftTrackPoint | None:
    """Normalize a single Trino state_vectors_data4 row into AircraftTrackPoint.

    Returns None for malformed coordinates or missing timestamps. Never fabricates data.
    """
    lat = row.get("lat")
    lon = row.get("lon")
    ts_raw = row.get("time")
    icao24 = row.get("icao24")
    if lat is None or lon is None or ts_raw is None or not icao24:
        return None
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None

    try:
        if isinstance(ts_raw, (int, float)):
            obs_dt = datetime.fromtimestamp(float(ts_raw), tz=timezone.utc)
        else:
            obs_dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
            if obs_dt.tzinfo is None:
                obs_dt = obs_dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None

    callsign = str(row.get("callsign")).strip().upper() if row.get("callsign") else None
    aid = callsign or str(icao24).strip().lower()

    alt_m = row.get("baroaltitude") if row.get("baroaltitude") is not None else row.get("geoaltitude")
    vel_mps = row.get("velocity")
    vrate_mps = row.get("vertrate")
    hdg = row.get("heading")
    on_ground = row.get("onground")

    return AircraftTrackPoint(
        aircraft_id=aid,
        simulation_id=None,
        data_origin=TrackDataOrigin.REAL,
        latitude=lat_f,
        longitude=lon_f,
        altitude_ft=round(float(alt_m) * M_TO_FT, 1) if alt_m is not None else None,
        groundspeed_kts=round(float(vel_mps) * MPS_TO_KTS, 1) if vel_mps is not None else None,
        heading_deg=round(float(hdg), 1) if hdg is not None else None,
        vertical_rate_fpm=round(float(vrate_mps) * MPS_TO_FPM, 0) if vrate_mps is not None else None,
        flight_phase="GROUND" if on_ground is True else ("AIRBORNE" if on_ground is False else None),
        recorded_at=datetime.now(tz=timezone.utc),
        source_timestamp=obs_dt,
        source="opensky_trino",
    )


class OpenSkyTrinoProvider:
    """Server-side OpenSky Trino historical data provider."""

    name = "opensky_trino"

    def __init__(
        self,
        host: str | None = None,
        user: str | None = None,
        password: str | None = None,
        catalog: str | None = None,
        schema: str | None = None,
        executor=None,
    ) -> None:
        self.host = host if host is not None else settings.opensky_trino_host
        self.user = (user if user is not None else settings.opensky_trino_user).strip()
        self.password = (password if password is not None else settings.opensky_trino_pass).strip()
        self.catalog = catalog if catalog is not None else settings.opensky_trino_catalog
        self.schema = schema if schema is not None else settings.opensky_trino_schema
        # Injectable executor for unit testing without live Trino credentials
        self._executor = executor

    @property
    def is_configured(self) -> bool:
        return bool(self._executor is not None or (self.user and self.password))

    def query_state_vectors(
        self, req: HistoricalQueryRequest
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Return (raw_rows, error_code). Never fabricates records."""
        if not self.is_configured:
            return [], "unconfigured"
        sql = build_trino_sql(req, self.catalog, self.schema)
        if self._executor is not None:
            try:
                rows = self._executor(sql, req)
                return (rows if isinstance(rows, list) else []), None
            except Exception as exc:
                return [], f"provider_error:{type(exc).__name__}"
        return [], "trino_driver_not_installed"
