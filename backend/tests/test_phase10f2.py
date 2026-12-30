"""Phase 10F.2 tests for universal aircraft model identification & spec lookup."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.fleet.identification import identify_aircraft_model
from app.fleet.specification_providers.base import (
    ProviderLookupResult,
    RetrievedSpecField,
    SpecificationProvider,
    SpecProvenance,
)
from app.fleet.specification_providers.catalogue_provider import CatalogueSpecificationProvider
from app.fleet.specification_providers.wikimedia_provider import (
    WikimediaSpecificationProvider,
    _wiki_cache,
)
from app.fleet.specification_service import SpecificationLookupService
from app.main import app

client = TestClient(app)


def test_aliases_variants_and_ambiguous_families() -> None:
    a359 = identify_aircraft_model("A359")
    assert a359.status == "identified"
    assert a359.manufacturer == "Airbus"
    assert a359.model == "A350-900"
    assert a359.catalogue_id == "airbus-a350"

    b738 = identify_aircraft_model("B738")
    assert b738.status == "identified"
    assert b738.manufacturer == "Boeing"
    assert b738.model == "737-800"

    c172s = identify_aircraft_model("C172S")
    assert c172s.status == "identified"
    assert c172s.manufacturer == "Cessna"
    assert c172s.model == "172S"

    e290 = identify_aircraft_model("Embraer E190-E2")
    assert e290.status == "identified"
    assert e290.manufacturer == "Embraer"
    assert e290.model == "E190-E2"
    assert e290.catalogue_id is None  # outside 22-entry catalogue

    fa8x = identify_aircraft_model("Dassault Falcon 8X")
    assert fa8x.status == "identified"
    assert fa8x.manufacturer == "Dassault"
    assert fa8x.variant == "8X"
    assert fa8x.engine_count == 3

    # Family-only queries must NOT guess a variant
    amb = identify_aircraft_model("A350")
    assert amb.status == "ambiguous"
    assert "Airbus A350-900" in amb.candidates
    assert "Airbus A350-1000" in amb.candidates

    amb787 = identify_aircraft_model("787")
    assert amb787.status == "ambiguous"
    assert len(amb787.candidates) >= 2

    unk = identify_aircraft_model("Zorgblatt X999")
    assert unk.status == "unknown"


def test_wikimedia_provider_template_parsing_rate_limit_and_timeout() -> None:
    _wiki_cache._store.clear()
    sample_wikitext = """
{{Aircraft specs
|length m=8.28
|span m=11.00
|height m=2.72
|empty weight kg=767
|max takeoff weight kg=1157
|cruise speed kts=122
|range nmi=640
|ceiling ft=14000
|eng1 number=1
|eng1 name=Lycoming IO-360-L2A
|eng1 type=flat-4 piston
|capacity=three passengers
}}
"""

    def ok_handler(request: httpx.Request) -> httpx.Response:
        if "list=search" in str(request.url):
            return httpx.Response(200, json={"query": {"search": [{"title": "Cessna 172"}]}})
        return httpx.Response(
            200,
            json={
                "query": {
                    "pages": {
                        "123": {
                            "title": "Cessna 172",
                            "revisions": [{"slots": {"main": {"*": sample_wikitext}}}],
                        }
                    }
                }
            },
        )

    provider = WikimediaSpecificationProvider(transport=httpx.MockTransport(ok_handler))
    res = asyncio.run(provider.lookup(identify_aircraft_model("Cessna 172S")))
    assert res.status == "ok"
    assert res.specs["length_m"].value == 8.28
    assert res.specs["max_takeoff_weight_kg"].value == 1157.0
    assert res.specs["cruise_speed_kts"].value == 122.0
    assert res.specs["max_range_nm"].value == 640.0
    assert res.specs["service_ceiling_ft"].value == 14000.0
    assert res.specs["length_m"].status == SpecProvenance.EXTERNAL_REFERENCE
    assert "wikipedia.org" in (res.specs["length_m"].source_url or "")

    _wiki_cache._store.clear()

    def limit_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="rate limited")

    p_lim = WikimediaSpecificationProvider(transport=httpx.MockTransport(limit_handler))
    r_lim = asyncio.run(p_lim.lookup(identify_aircraft_model("Pilatus PC-12")))
    assert r_lim.status == "rate_limited"

    _wiki_cache._store.clear()

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout")

    p_to = WikimediaSpecificationProvider(transport=httpx.MockTransport(timeout_handler))
    r_to = asyncio.run(p_to.lookup(identify_aircraft_model("Pilatus PC-12")))
    assert r_to.status == "unavailable"


def test_conflict_detection_preserves_verified_manufacturer() -> None:
    class ConflictingExternal(SpecificationProvider):
        name = "mock_external"

        async def lookup(self, identified):
            now = datetime.now(tz=timezone.utc)
            return ProviderLookupResult(
                provider_name=self.name,
                status="partial",
                source_name="Mock External",
                specs={
                    "engine_count": RetrievedSpecField(
                        value=4,  # conflicts with verified 2!
                        unit="engines",
                        source_name="Mock External",
                        status=SpecProvenance.EXTERNAL_REFERENCE,
                        retrieved_at=now,
                    ),
                    "wingspan_m": RetrievedSpecField(
                        value=64.75,
                        unit="m",
                        source_name="Mock External",
                        status=SpecProvenance.EXTERNAL_REFERENCE,
                        retrieved_at=now,
                    ),
                },
            )

    svc = SpecificationLookupService(
        providers=[CatalogueSpecificationProvider(), ConflictingExternal()]
    )
    res = asyncio.run(svc.lookup("Airbus A350-900"))
    assert res.specs["engine_count"].value == 2
    assert res.specs["engine_count"].status == SpecProvenance.VERIFIED_MANUFACTURER
    assert res.specs["wingspan_m"].value == 64.75
    assert res.specs["wingspan_m"].status == SpecProvenance.EXTERNAL_REFERENCE
    assert len(res.conflicts) == 1
    assert res.conflicts[0].field_name == "engine_count"


def test_fleet_identification_and_lookup_api_endpoints() -> None:
    r1 = client.post("/api/fleet/identify-model", json={"query": "B789"})
    assert r1.status_code == 200
    assert r1.json()["status"] == "identified"
    assert r1.json()["manufacturer"] == "Boeing"
    assert r1.json()["model"] == "787-9"

    r_amb = client.post("/api/fleet/specifications/lookup", json={"query": "A350"})
    assert r_amb.status_code == 200
    assert r_amb.json()["identification_status"] == "ambiguous"
    assert len(r_amb.json()["candidates"]) >= 2

    mock_ext = ProviderLookupResult(
        provider_name="wikimedia_external_reference",
        status="ok",
        source_name="Wikipedia (External Reference)",
        source_url="https://en.wikipedia.org/wiki/Dassault_Falcon_7X",
        specs={
            "max_range_nm": RetrievedSpecField(
                value=5950,
                unit="NM",
                source_name="Wikipedia (External Reference)",
                source_url="https://en.wikipedia.org/wiki/Dassault_Falcon_7X",
                status=SpecProvenance.EXTERNAL_REFERENCE,
                applicable_variant="8X",
                retrieved_at=datetime.now(tz=timezone.utc),
            )
        },
    )
    with patch(
        "app.fleet.specification_providers.wikimedia_provider.WikimediaSpecificationProvider.lookup",
        new=AsyncMock(return_value=mock_ext),
    ):
        r2 = client.post("/api/fleet/specifications/lookup", json={"query": "Dassault Falcon 8X"})
        assert r2.status_code == 200
        body = r2.json()
        assert body["identification_status"] == "identified"
        assert body["specs"]["max_range_nm"]["value"] == 5950
        assert body["specs"]["max_range_nm"]["status"] == "EXTERNAL_REFERENCE"
