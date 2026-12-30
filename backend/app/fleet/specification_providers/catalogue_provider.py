"""Priority-1 provider backed by the existing 22-entry verified catalogue."""

from __future__ import annotations

from datetime import datetime, timezone

from app.fleet.catalogue import get_catalogue_model
from app.fleet.identification import IdentificationResult
from app.fleet.models import ProvenanceStatus
from app.fleet.specification_providers.base import (
    ProviderLookupResult,
    RetrievedSpecField,
    SpecificationProvider,
    SpecProvenance,
)


class CatalogueSpecificationProvider(SpecificationProvider):
    name = "local_catalogue"

    async def lookup(self, identified: IdentificationResult) -> ProviderLookupResult:
        now = datetime.now(tz=timezone.utc)
        if not identified.catalogue_id:
            return ProviderLookupResult(
                provider_name=self.name,
                status="not_found",
                message="Model not present in built-in 22-entry catalogue.",
                retrieved_at=now,
            )

        entry = get_catalogue_model(identified.catalogue_id)
        if entry is None:
            return ProviderLookupResult(
                provider_name=self.name,
                status="not_found",
                message=f"Catalogue entry '{identified.catalogue_id}' not found.",
                retrieved_at=now,
            )

        specs: dict[str, RetrievedSpecField] = {
            "manufacturer": RetrievedSpecField(
                value=entry.manufacturer,
                source_name=entry.source_name,
                source_url=entry.source_url,
                status=SpecProvenance.VERIFIED_MANUFACTURER,
                applicable_variant=identified.variant or entry.model,
                retrieved_at=now,
            ),
            "family": RetrievedSpecField(
                value=entry.family,
                source_name=entry.source_name,
                source_url=entry.source_url,
                status=SpecProvenance.VERIFIED_MANUFACTURER,
                applicable_variant=entry.family,
                retrieved_at=now,
            ),
            "category": RetrievedSpecField(
                value=entry.category,
                source_name=entry.source_name,
                source_url=entry.source_url,
                status=SpecProvenance.VERIFIED_MANUFACTURER,
                applicable_variant=entry.family,
                retrieved_at=now,
            ),
        }

        for k, sf in entry.specs.items():
            if sf.status == ProvenanceStatus.VERIFIED and sf.value is not None:
                specs[k] = RetrievedSpecField(
                    value=sf.value,
                    unit=sf.unit,
                    source_name=sf.source_name or entry.source_name,
                    source_url=sf.source_url or entry.source_url,
                    status=SpecProvenance.VERIFIED_MANUFACTURER,
                    applicable_variant=entry.family,
                    retrieved_at=sf.verified_at or now,
                )

        return ProviderLookupResult(
            provider_name=self.name,
            status="partial",
            source_name=entry.source_name,
            source_url=entry.source_url,
            message=(
                "Matched existing verified catalogue entry for identity & engine family. "
                "Variant-specific weights/performance checked externally."
            ),
            specs=specs,
            retrieved_at=now,
        )
