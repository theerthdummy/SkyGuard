"""Aviation data API routes backed by modular external/reference providers."""

from fastapi import APIRouter, HTTPException, Query

from app.aviation.airport_repository import AirportRepository
from app.aviation.opensky_client import OpenSkyClient
from app.aviation.schemas import (
    Airport,
    AirportListResponse,
    AviationStatusResponse,
    SigmetResponse,
    TafResponse,
    TrafficResponse,
    WeatherResponse,
)
from app.aviation.weather_client import AviationWeatherClient
from app.core.config import settings

router = APIRouter(tags=["aviation"])

opensky_client = OpenSkyClient(
    client_id=settings.opensky_client_id,
    client_secret=settings.opensky_client_secret,
    api_base_url=settings.opensky_api_base_url,
    token_url=settings.opensky_token_url,
    cache_ttl_seconds=settings.opensky_cache_ttl_seconds,
)

weather_client = AviationWeatherClient(
    base_url=settings.aviation_weather_base_url,
    cache_ttl_seconds=settings.aviation_weather_cache_ttl_seconds,
)

airport_repo = AirportRepository(data_dir=settings.airports_data_dir)


@router.get("/status", response_model=AviationStatusResponse)
def aviation_status() -> AviationStatusResponse:
    """Report configuration and cache status for all aviation providers."""
    return AviationStatusResponse(
        providers=[
            opensky_client.status(),
            weather_client.status(),
            airport_repo.status(),
        ]
    )


@router.get("/traffic", response_model=TrafficResponse)
async def get_traffic(
    lamin: float | None = Query(default=None, ge=-90, le=90),
    lomin: float | None = Query(default=None, ge=-180, le=180),
    lamax: float | None = Query(default=None, ge=-90, le=90),
    lomax: float | None = Query(default=None, ge=-180, le=180),
) -> TrafficResponse:
    """Retrieve normalized live aircraft states from OpenSky Network."""
    bbox_values = (lamin, lomin, lamax, lomax)
    if any(v is not None for v in bbox_values) and not all(
        v is not None for v in bbox_values
    ):
        raise HTTPException(
            status_code=400,
            detail="Provide all four bounding-box parameters: lamin, lomin, lamax, lomax.",
        )
    return await opensky_client.get_traffic(
        lamin=lamin, lomin=lomin, lamax=lamax, lomax=lomax
    )


@router.get("/weather/metar", response_model=WeatherResponse)
async def get_metar(
    ids: str | None = Query(
        default=None, description="Comma-separated ICAO station IDs, e.g. VOHS,VIDP"
    ),
    bbox: str | None = Query(
        default=None, description="Bounding box lat0,lon0,lat1,lon1"
    ),
) -> WeatherResponse:
    """Retrieve normalized METAR observations from AviationWeather.gov."""
    return await weather_client.get_metar(ids=ids, bbox=bbox)


@router.get("/weather/taf", response_model=TafResponse)
async def get_taf(
    ids: str | None = Query(
        default=None, description="Comma-separated ICAO station IDs, e.g. VOHS,VIDP"
    ),
    bbox: str | None = Query(
        default=None, description="Bounding box lat0,lon0,lat1,lon1"
    ),
) -> TafResponse:
    """Retrieve normalized TAF forecasts from AviationWeather.gov."""
    return await weather_client.get_taf(ids=ids, bbox=bbox)


@router.get("/weather/sigmets", response_model=SigmetResponse)
async def get_sigmets(
    bbox: str | None = Query(
        default=None, description="Bounding box lat0,lon0,lat1,lon1"
    ),
) -> SigmetResponse:
    """Retrieve normalized international SIGMET advisories."""
    return await weather_client.get_sigmets(bbox=bbox)


@router.get("/airports", response_model=AirportListResponse)
def list_airports(
    q: str | None = Query(default=None, description="Filter by ICAO, IATA, name, or city"),
    lamin: float | None = Query(default=None, ge=-90, le=90),
    lomin: float | None = Query(default=None, ge=-180, le=180),
    lamax: float | None = Query(default=None, ge=-90, le=90),
    lomax: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=200, ge=1, le=1000),
) -> AirportListResponse:
    """Search OurAirports reference dataset (not certified operational data)."""
    return airport_repo.list_airports(
        q=q, lamin=lamin, lomin=lomin, lamax=lamax, lomax=lomax, limit=limit
    )


@router.get("/airports/{identifier}", response_model=Airport)
def get_airport(identifier: str) -> Airport:
    """Lookup a single airport by ICAO or IATA code."""
    if not airport_repo.is_loaded:
        raise HTTPException(
            status_code=503,
            detail="OurAirports dataset is not loaded in data/airports/.",
        )
    airport = airport_repo.get_by_identifier(identifier)
    if airport is None:
        raise HTTPException(
            status_code=404,
            detail=f"Airport '{identifier.upper()}' not found.",
        )
    return airport


@router.get("/airports/{identifier}/nearby", response_model=AirportListResponse)
def get_nearby_airports(
    identifier: str,
    radius_nm: float = Query(default=250.0, gt=0, le=2000),
    limit: int = Query(default=20, ge=1, le=100),
) -> AirportListResponse:
    """Find nearby alternate airports from the OurAirports reference dataset."""
    return airport_repo.find_nearby(
        identifier=identifier, radius_nm=radius_nm, limit=limit
    )
