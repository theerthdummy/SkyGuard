"""Phase 10E FastAPI routes for Historical OpenSky Trino flight data."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status

from app.api.routes.replay import track_repo
from app.historical.models import (
    HistoricalImportRecord,
    HistoricalImportStatus,
    HistoricalQueryPreviewResponse,
    HistoricalQueryRequest,
    HistoricalStatusResponse,
)
from app.historical.provider import (
    OpenSkyTrinoProvider,
    build_trino_sql,
    compute_query_hash,
    format_duration,
    normalize_historical_row,
)
from app.historical.repository import HistoricalImportRepository
from app.models.replay import TrackDataOrigin

router = APIRouter(tags=["historical"])

historical_provider = OpenSkyTrinoProvider()
import_repo = HistoricalImportRepository()


@router.get("/status", response_model=HistoricalStatusResponse)
def get_historical_status() -> HistoricalStatusResponse:
    real_flights = track_repo.list_flights(data_origin=TrackDataOrigin.REAL)
    real_pts = sum(f.point_count for f in real_flights)
    return HistoricalStatusResponse(
        server=historical_provider.host,
        catalog=historical_provider.catalog,
        schema_name=historical_provider.schema,
        configured=historical_provider.is_configured,
        status="configured" if historical_provider.is_configured else "unconfigured",
        total_imports=import_repo.count_all(),
        total_real_track_points=real_pts,
    )


@router.post("/query/preview", response_model=HistoricalQueryPreviewResponse)
def preview_historical_query(
    req: HistoricalQueryRequest,
) -> HistoricalQueryPreviewResponse:
    dur = (req.end_utc - req.start_utc).total_seconds()
    sql = build_trino_sql(req, historical_provider.catalog, historical_provider.schema)
    return HistoricalQueryPreviewResponse(
        query_hash=compute_query_hash(req),
        icao24=req.icao24.lower() if req.icao24 else None,
        callsign=req.callsign.upper() if req.callsign else None,
        start_utc=req.start_utc,
        end_utc=req.end_utc,
        duration_seconds=round(dur, 1),
        duration_human=format_duration(dur),
        limit=req.limit,
        sql_preview=sql,
        provider_configured=historical_provider.is_configured,
        message=(
            "Query validated and ready to import."
            if historical_provider.is_configured
            else "OpenSky Trino credentials are not configured (set OPENSKY_TRINO_USER and OPENSKY_TRINO_PASS in backend/.env)."
        ),
    )


@router.post("/import", response_model=HistoricalImportRecord)
def import_historical_data(req: HistoricalQueryRequest) -> HistoricalImportRecord:
    qhash = compute_query_hash(req)
    existing = import_repo.get_by_hash(qhash)
    if existing is not None and existing.status in (
        HistoricalImportStatus.COMPLETED,
        HistoricalImportStatus.PARTIAL,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate historical query already imported (import_id: {existing.import_id}).",
        )

    if not historical_provider.is_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "OpenSky Trino historical data service is not configured. "
                "Request approved access at opensky-network.org and set "
                "OPENSKY_TRINO_USER and OPENSKY_TRINO_PASS in backend/.env."
            ),
        )

    raw_rows, err = historical_provider.query_state_vectors(req)
    if err is not None:
        rec = HistoricalImportRecord(
            import_id=f"imp-{uuid.uuid4().hex[:8]}",
            query_hash=qhash,
            icao24=req.icao24,
            callsign=req.callsign,
            start_utc=req.start_utc,
            end_utc=req.end_utc,
            limit=req.limit,
            status=HistoricalImportStatus.UNAVAILABLE if err == "unconfigured" else HistoricalImportStatus.FAILED,
            error_message=err,
            imported_at=datetime.now(tz=timezone.utc),
        )
        return import_repo.save(rec)

    accepted_pts = []
    rejected = 0
    for row in raw_rows:
        pt = normalize_historical_row(row)
        if pt is None:
            rejected += 1
        else:
            accepted_pts.append(pt)

    inserted = track_repo.record_points(accepted_pts) if accepted_pts else 0
    dups = max(0, len(accepted_pts) - inserted)
    imp_status = (
        HistoricalImportStatus.COMPLETED
        if rejected == 0
        else HistoricalImportStatus.PARTIAL
    )
    rec = HistoricalImportRecord(
        import_id=f"imp-{uuid.uuid4().hex[:8]}",
        query_hash=qhash,
        icao24=req.icao24,
        callsign=req.callsign,
        start_utc=req.start_utc,
        end_utc=req.end_utc,
        limit=req.limit,
        status=imp_status,
        total_fetched=len(raw_rows),
        accepted_records=inserted,
        rejected_records=rejected,
        duplicate_records=dups,
        imported_at=datetime.now(tz=timezone.utc),
    )
    return import_repo.save(rec)


@router.get("/imports", response_model=list[HistoricalImportRecord])
def list_historical_imports() -> list[HistoricalImportRecord]:
    return import_repo.list_all()


@router.get("/imports/{import_id}", response_model=HistoricalImportRecord)
def get_historical_import(import_id: str) -> HistoricalImportRecord:
    rec = import_repo.get(import_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Historical import '{import_id}' not found.",
        )
    return rec


@router.get("/flights")
def list_historical_real_flights() -> list[dict]:
    flights = track_repo.list_flights(data_origin=TrackDataOrigin.REAL)
    return [f.model_dump(mode="json") for f in flights]


@router.get("/flights/{flight_id}/track")
def get_historical_real_flight_track(flight_id: str) -> dict:
    pts, total, step = track_repo.get_track(flight_id, data_origin=TrackDataOrigin.REAL)
    return {
        "flight_id": flight_id,
        "data_origin": "REAL",
        "total_points": total,
        "sample_step": step,
        "points": [p.model_dump(mode="json") for p in pts],
    }
