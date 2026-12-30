"""Orchestrator for universal aircraft model identification & spec lookup (Phase 10F.2).

Lookup priority:
1. Existing 22-entry verified catalogue (never overwritten by weaker sources).
2. External reference provider (Wikipedia structured specs / variant tables).
3. Surface any conflicts explicitly; leave unsupported fields UNKNOWN (None).
"""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.fleet.identification import IdentificationResult, identify_aircraft_model
from app.fleet.specification_providers.base import (
    ProviderLookupResult,
    RetrievedSpecField,
    SpecConflict,
    SpecificationProvider,
    SpecProvenance,
)
from app.fleet.specification_providers.catalogue_provider import CatalogueSpecificationProvider
from app.fleet.specification_providers.wikimedia_provider import WikimediaSpecificationProvider


class ModelLookupResponse(BaseModel):
    query: str
    identification_status: str  # identified | ambiguous | unknown
    manufacturer: str | None = None
    family: str | None = None
    model: str | None = None
    variant: str | None = None
    category: str = "Custom"
    engine_count: int | None = None
    engine_type: str | None = None
    catalogue_id: str | None = None
    confidence: float = 0.0
    candidates: list[str] = Field(default_factory=list)
    notes: str | None = None
    overall_status: str = "unavailable"  # ok | partial | ambiguous | unavailable | not_found
    specs: dict[str, RetrievedSpecField] = Field(default_factory=dict)
    conflicts: list[SpecConflict] = Field(default_factory=list)
    providers_queried: list[dict] = Field(default_factory=list)
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


def _is_conflict(a: RetrievedSpecField, b: RetrievedSpecField, field_name: str = "") -> bool:
    if a.value is None or b.value is None:
        return False
    if isinstance(a.value, (int, float)) and isinstance(b.value, (int, float)):
        if a.value == 0 and b.value == 0:
            return False
        denom = max(abs(float(a.value)), abs(float(b.value)), 1e-9)
        return abs(float(a.value) - float(b.value)) / denom > 0.02
    sa = str(a.value).strip().lower()
    sb = str(b.value).strip().lower()
    if sa == sb:
        return False
    # Treat refined wording (e.g. "Turbofan" vs "high-bypass turbofan") as compatible
    if field_name == "engine_type" and (sa in sb or sb in sa):
        return False
    return True


class SpecificationLookupService:
    def __init__(self, providers: list[SpecificationProvider] | None = None) -> None:
        self.providers = providers or [
            CatalogueSpecificationProvider(),
            WikimediaSpecificationProvider(),
        ]

    def identify(self, query: str) -> IdentificationResult:
        return identify_aircraft_model(query)

    async def lookup(self, query: str) -> ModelLookupResponse:
        identified = self.identify(query)
        now = datetime.now(tz=timezone.utc)

        if identified.status == "ambiguous":
            return ModelLookupResponse(
                query=query,
                identification_status="ambiguous",
                manufacturer=identified.manufacturer,
                family=identified.family,
                model=identified.model,
                variant=None,
                category=identified.category,
                engine_count=identified.engine_count,
                engine_type=identified.engine_type,
                catalogue_id=identified.catalogue_id,
                confidence=identified.confidence,
                candidates=identified.candidates,
                notes=identified.notes,
                overall_status="ambiguous",
                retrieved_at=now,
            )

        merged: dict[str, RetrievedSpecField] = {}
        conflicts: list[SpecConflict] = []
        queried: list[dict] = []

        for provider in self.providers:
            res: ProviderLookupResult = await provider.lookup(identified)
            queried.append(
                {
                    "provider": res.provider_name,
                    "status": res.status,
                    "source_name": res.source_name,
                    "source_url": res.source_url,
                    "message": res.message,
                    "fields_returned": len(res.specs),
                }
            )
            for field_name, sf in res.specs.items():
                if sf.value is None:
                    continue
                if field_name not in merged:
                    merged[field_name] = sf
                else:
                    existing = merged[field_name]
                    # Never overwrite VERIFIED_MANUFACTURER with EXTERNAL_REFERENCE
                    if _is_conflict(existing, sf, field_name):
                        conflicts.append(
                            SpecConflict(
                                field_name=field_name,
                                values=[existing, sf],
                                note=(
                                    f"Conflict between {existing.source_name} ({existing.value}) "
                                    f"and {sf.source_name} ({sf.value}). Higher-priority source kept."
                                ),
                            )
                        )

        # Ensure key identity fields reflect identification only when confirmed
        if "engine_count" not in merged and identified.engine_count is not None:
            merged["engine_count"] = RetrievedSpecField(
                value=identified.engine_count,
                unit="engines",
                source_name="Built-in Alias Table",
                status=SpecProvenance.EXTERNAL_REFERENCE,
                applicable_variant=identified.variant or identified.model,
                retrieved_at=now,
            )
        if "engine_type" not in merged and identified.engine_type is not None:
            merged["engine_type"] = RetrievedSpecField(
                value=identified.engine_type,
                source_name="Built-in Alias Table",
                status=SpecProvenance.EXTERNAL_REFERENCE,
                applicable_variant=identified.variant or identified.model,
                retrieved_at=now,
            )

        any_ok = any(q["status"] in ("ok", "partial") for q in queried)
        overall = (
            "ok"
            if len(merged) >= 5
            else ("partial" if merged or any_ok else "unavailable")
        )

        return ModelLookupResponse(
            query=query,
            identification_status=identified.status,
            manufacturer=identified.manufacturer,
            family=identified.family,
            model=identified.model,
            variant=identified.variant,
            category=identified.category,
            engine_count=identified.engine_count,
            engine_type=identified.engine_type,
            catalogue_id=identified.catalogue_id,
            confidence=identified.confidence,
            candidates=identified.candidates,
            notes=identified.notes,
            overall_status=overall,
            specs=merged,
            conflicts=conflicts,
            providers_queried=queried,
            retrieved_at=now,
        )
