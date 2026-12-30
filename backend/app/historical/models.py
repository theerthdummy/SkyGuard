"""Pydantic models for Phase 10E OpenSky Trino historical flight data."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class HistoricalImportStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"
    FAILED = "FAILED"


class HistoricalQueryRequest(BaseModel):
    """Bounded UTC historical query request (no arbitrary 7-day cap)."""

    icao24: str | None = Field(default=None, max_length=12)
    callsign: str | None = Field(default=None, max_length=16)
    start_utc: datetime
    end_utc: datetime
    limit: int = Field(default=1000, ge=1, le=5000)

    @model_validator(mode="after")
    def validate_range(self) -> "HistoricalQueryRequest":
        s = self.start_utc if self.start_utc.tzinfo else self.start_utc.replace(tzinfo=timezone.utc)
        e = self.end_utc if self.end_utc.tzinfo else self.end_utc.replace(tzinfo=timezone.utc)
        if e <= s:
            raise ValueError("end_utc must be later than start_utc.")
        if not (self.icao24 and self.icao24.strip()) and not (self.callsign and self.callsign.strip()):
            raise ValueError("Provide either icao24 or callsign for bounded historical queries.")
        self.start_utc = s.astimezone(timezone.utc)
        self.end_utc = e.astimezone(timezone.utc)
        return self


class HistoricalQueryPreviewResponse(BaseModel):
    query_hash: str
    icao24: str | None = None
    callsign: str | None = None
    start_utc: datetime
    end_utc: datetime
    duration_seconds: float
    duration_human: str
    limit: int
    sql_preview: str
    provider: str = "opensky_trino"
    provider_configured: bool = False
    message: str


class HistoricalImportRecord(BaseModel):
    import_id: str
    query_hash: str
    provider: str = "opensky_trino"
    icao24: str | None = None
    callsign: str | None = None
    start_utc: datetime
    end_utc: datetime
    limit: int
    status: HistoricalImportStatus
    total_fetched: int = 0
    accepted_records: int = 0
    rejected_records: int = 0
    duplicate_records: int = 0
    error_message: str | None = None
    imported_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class HistoricalStatusResponse(BaseModel):
    provider: str = "opensky_trino"
    server: str
    catalog: str
    schema_name: str
    table: str = "state_vectors_data4"
    configured: bool
    status: str  # configured | unconfigured
    documentation_url: str = "https://opensky-network.org/data/trino"
    access_requirements: str = (
        "Requires approved OpenSky Network historical data access (My OpenSky -> Request Data Access) "
        "and server-side OPENSKY_TRINO_USER / OPENSKY_TRINO_PASS credentials."
    )
    max_rows_per_query: int = 5000
    total_imports: int = 0
    total_real_track_points: int = 0
