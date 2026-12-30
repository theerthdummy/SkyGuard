"""Global airport and runway intelligence REST API routes."""

from fastapi import APIRouter, HTTPException, Query

from app.database.airport_db_repository import AirportDBRepository
from app.models.airport import (
    AirportDatasetStatsResponse,
    AirportDetailResponse,
    AirportMapResponse,
    AirportPageResponse,
    AirportRunwaysResponse,
    AirportStatistics,
    NearbyAirportsResponse,
)

router = APIRouter(tags=["airports"])
repo = AirportDBRepository()


@router.get("/dataset/stats", response_model=AirportDatasetStatsResponse)
def get_dataset_stats() -> AirportDatasetStatsResponse:
    """Return global dataset row counts, missing-geometry stats, and last ingestion date."""
    return repo.dataset_stats()


@router.get("/dataset/coverage")
def get_dataset_coverage() -> dict:
    """Return global airport counts grouped by continent, type, and top countries."""
    return repo.coverage_report()


@router.get("/map", response_model=AirportMapResponse)
def get_airports_for_map(
    lamin: float = Query(..., description="South latitude (clamped to -90..90)"),
    lomin: float = Query(..., description="West longitude (supports wrapped/antimeridian)"),
    lamax: float = Query(..., description="North latitude (clamped to -90..90)"),
    lomax: float = Query(..., description="East longitude (supports wrapped/antimeridian)"),
    zoom: float = Query(..., ge=0, le=22),
    country: str | None = Query(default=None),
    airport_type: str | None = Query(default=None),
    min_runway_ft: float | None = Query(default=None, ge=0),
    paved_only: bool | None = Query(default=None),
    open_only: bool | None = Query(default=None),
    limit: int = Query(default=6000, ge=1, le=10000),
) -> AirportMapResponse:
    """Return worldwide zoom-aware clustered/tiered GeoJSON airports and local runway geometry."""
    return repo.get_map_viewport(
        lamin=lamin,
        lomin=lomin,
        lamax=lamax,
        lomax=lomax,
        zoom=zoom,
        country=country,
        airport_type=airport_type,
        min_runway_ft=min_runway_ft,
        paved_only=paved_only,
        open_only=open_only,
        limit=limit,
    )


@router.get("/nearby", response_model=NearbyAirportsResponse)
def get_nearby_airports(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_nm: float = Query(default=150.0, gt=0, le=2000),
    airport_type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
) -> NearbyAirportsResponse:
    """Search global airports within a geographic radius (NM)."""
    return repo.find_nearby(
        lat=lat,
        lon=lon,
        radius_nm=radius_nm,
        airport_type=airport_type,
        limit=limit,
    )


@router.get("", response_model=AirportPageResponse)
def list_airports(
    q: str | None = Query(default=None),
    country: str | None = Query(default=None),
    airport_type: str | None = Query(default=None),
    lamin: float | None = Query(default=None, ge=-90, le=90),
    lomin: float | None = Query(default=None, ge=-180, le=180),
    lamax: float | None = Query(default=None, ge=-90, le=90),
    lomax: float | None = Query(default=None, ge=-180, le=180),
    min_runway_ft: float | None = Query(default=None, ge=0),
    paved_only: bool | None = Query(default=None),
    open_only: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=250),
) -> AirportPageResponse:
    """Paginated global airport search with spatial and runway filters."""
    return repo.search_airports(
        q=q,
        country=country,
        airport_type=airport_type,
        lamin=lamin,
        lomin=lomin,
        lamax=lamax,
        lomax=lomax,
        min_runway_ft=min_runway_ft,
        paved_only=paved_only,
        open_only=open_only,
        page=page,
        page_size=page_size,
    )


@router.get("/{ident}/runways", response_model=AirportRunwaysResponse)
def get_airport_runways(ident: str) -> AirportRunwaysResponse:
    """Return all runway records and geometry availability for an airport."""
    res = repo.get_runways(ident)
    if res is None:
        raise HTTPException(
            status_code=404, detail=f"Airport '{ident.upper()}' not found."
        )
    return res


@router.get("/{ident}/statistics", response_model=AirportStatistics)
def get_airport_statistics(ident: str) -> AirportStatistics:
    """Return dispatch-relevant computed statistics for an airport."""
    stats = repo.get_statistics(ident)
    if stats is None:
        raise HTTPException(
            status_code=404, detail=f"Airport '{ident.upper()}' not found."
        )
    return stats


@router.get("/{ident}", response_model=AirportDetailResponse)
def get_airport_detail(ident: str) -> AirportDetailResponse:
    """Return full airport identity, runways, frequencies, navaids, and statistics."""
    detail = repo.get_airport_detail(ident)
    if detail is None:
        raise HTTPException(
            status_code=404, detail=f"Airport '{ident.upper()}' not found."
        )
    return detail
