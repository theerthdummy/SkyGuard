"""Pydantic response models for global airport and runway intelligence."""

from typing import Any

from pydantic import BaseModel, Field


class AirportSummary(BaseModel):
    """Lightweight airport record for search, nearby lists, and map layers."""

    id: int
    ident: str
    icao_code: str | None = None
    iata_code: str | None = None
    name: str
    type: str | None = None
    latitude: float
    longitude: float
    elevation_ft: float | None = None
    continent: str | None = None
    iso_country: str | None = None
    iso_region: str | None = None
    municipality: str | None = None
    scheduled_service: str | None = None
    gps_code: str | None = None
    local_code: str | None = None
    source: str = "ourairports"
    last_updated: str | None = None
    distance_nm: float | None = None
    longest_runway_ft: float | None = None
    has_paved_runway: bool | None = None


class RunwayDetail(BaseModel):
    """Normalized runway record with feet/meters and geometry availability."""

    id: int
    airport_ident: str
    length_ft: float | None = None
    length_m: float | None = None
    width_ft: float | None = None
    width_m: float | None = None
    surface: str | None = None
    is_paved: bool | None = None
    lighted: bool | None = None
    closed: bool | None = None
    low_end_ident: str | None = None
    high_end_ident: str | None = None
    low_end_latitude: float | None = None
    low_end_longitude: float | None = None
    high_end_latitude: float | None = None
    high_end_longitude: float | None = None
    has_geometry: bool = False
    geometry: dict[str, Any] | None = Field(
        default=None,
        description="GeoJSON LineString centerline when both runway endpoints exist.",
    )
    source: str = "ourairports"
    last_updated: str | None = None


class AirportFrequencyDetail(BaseModel):
    id: int
    airport_ident: str
    type: str | None = None
    description: str | None = None
    frequency_mhz: float | None = None
    source: str = "ourairports"


class NavaidDetail(BaseModel):
    id: int
    identifier: str | None = None
    name: str | None = None
    type: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    frequency_khz: float | None = None
    associated_airport: str | None = None
    distance_nm: float | None = None
    source: str = "ourairports"


class AirportStatistics(BaseModel):
    """Dispatch-relevant statistics derived strictly from reference data."""

    airport_ident: str
    total_runways: int = 0
    open_runways: int = 0
    closed_runways: int = 0
    unknown_status_runways: int = 0
    runways_with_geometry: int = 0
    runways_missing_geometry: int = 0
    longest_runway_ft: float | None = None
    shortest_runway_ft: float | None = None
    paved_runways: int = 0
    unpaved_runways: int = 0
    unknown_surface_runways: int = 0
    surface_distribution: dict[str, int] = Field(default_factory=dict)
    lighted_runways: int = 0
    unlighted_runways: int = 0
    unknown_lighting_runways: int = 0
    elevation_ft: float | None = None
    frequency_count: int = 0
    associated_navaid_count: int = 0
    infrastructure_completeness_pct: float = 0.0
    reference_only: bool = True


class AirportDetailResponse(BaseModel):
    airport: AirportSummary
    country_name: str | None = None
    region_name: str | None = None
    runways: list[RunwayDetail] = Field(default_factory=list)
    frequencies: list[AirportFrequencyDetail] = Field(default_factory=list)
    navaids: list[NavaidDetail] = Field(default_factory=list)
    statistics: AirportStatistics
    last_ingestion_at: str | None = None
    disclaimer: str = (
        "OurAirports reference data only — not certified for operational dispatch or navigation."
    )


class AirportPageResponse(BaseModel):
    items: list[AirportSummary] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50
    total_pages: int = 0
    last_ingestion_at: str | None = None


class AirportRunwaysResponse(BaseModel):
    airport_ident: str
    runways: list[RunwayDetail] = Field(default_factory=list)
    count: int = 0


class NearbyAirportsResponse(BaseModel):
    latitude: float
    longitude: float
    radius_nm: float
    items: list[AirportSummary] = Field(default_factory=list)
    count: int = 0


class AirportMapResponse(BaseModel):
    """Viewport-scoped GeoJSON payload for efficient MapLibre rendering."""

    mode: str  # "clusters" or "airports"
    zoom: float
    total_in_viewport: int
    airports_geojson: dict[str, Any]
    runways_geojson: dict[str, Any] | None = None
    last_ingestion_at: str | None = None


class AirportDatasetStatsResponse(BaseModel):
    loaded: bool
    last_ingestion_at: str | None = None
    airports_count: int = 0
    runways_count: int = 0
    frequencies_count: int = 0
    navaids_count: int = 0
    runways_missing_geometry: int = 0
    countries_count: int = 0
    regions_count: int = 0
    last_run: dict[str, Any] | None = None
