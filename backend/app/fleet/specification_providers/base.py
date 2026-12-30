"""Base interfaces and models for aircraft specification providers (Phase 10F.2)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.fleet.identification import IdentificationResult


class SpecProvenance(str, Enum):
    VERIFIED_MANUFACTURER = "VERIFIED_MANUFACTURER"
    VERIFIED_AUTHORITY = "VERIFIED_AUTHORITY"
    EXTERNAL_REFERENCE = "EXTERNAL_REFERENCE"
    USER_CONFIGURED = "USER_CONFIGURED"
    ESTIMATED = "ESTIMATED"
    UNKNOWN = "UNKNOWN"


class RetrievedSpecField(BaseModel):
    value: float | int | str | None = None
    unit: str | None = None
    source_name: str | None = None
    source_url: str | None = None
    status: SpecProvenance = SpecProvenance.UNKNOWN
    applicable_variant: str | None = None
    retrieved_at: datetime | None = None
    note: str | None = None


class SpecConflict(BaseModel):
    field_name: str
    values: list[RetrievedSpecField] = Field(default_factory=list)
    note: str = "Sources reported different values for this field."


class ProviderLookupResult(BaseModel):
    provider_name: str
    status: str  # ok | partial | unavailable | rate_limited | not_found
    source_name: str | None = None
    source_url: str | None = None
    message: str | None = None
    specs: dict[str, RetrievedSpecField] = Field(default_factory=dict)
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class SpecificationProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def lookup(self, identified: IdentificationResult) -> ProviderLookupResult:
        """Retrieve specifications for an identified aircraft model/variant."""
