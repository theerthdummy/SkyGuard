"""Searchable aircraft model catalogue (Phase 10B).

Stores ONLY manufacturer-verifiable identity & engine configuration metadata.
Detailed variant-specific weights, fuel burn, and takeoff/landing distances are
intentionally kept UNKNOWN (None) so no specifications are ever fabricated.
"""

from datetime import datetime, timezone

from app.fleet.models import CatalogueModel, ProvenanceStatus, SpecField

_UNKNOWN_NOTE = "Variant-specific value not loaded; enter manually or verify from AFM."


def _unknown(unit: str | None = None) -> SpecField:
    return SpecField(
        value=None,
        unit=unit,
        source_name=None,
        source_url=None,
        status=ProvenanceStatus.UNKNOWN,
        verified_at=None,
    )


def _entry(
    cid: str,
    manufacturer: str,
    model: str,
    family: str,
    category: str,
    engine_count: int,
    engine_type: str,
    source_name: str,
    source_url: str,
) -> CatalogueModel:
    now = datetime(2026, 12, 28, tzinfo=timezone.utc)
    return CatalogueModel(
        catalogue_id=cid,
        manufacturer=manufacturer,
        model=model,
        family=family,
        category=category,
        engine_count=engine_count,
        engine_type=engine_type,
        source_name=source_name,
        source_url=source_url,
        specs={
            "engine_count": SpecField(
                value=engine_count,
                unit="engines",
                source_name=source_name,
                source_url=source_url,
                status=ProvenanceStatus.VERIFIED,
                verified_at=now,
            ),
            "engine_type": SpecField(
                value=engine_type,
                unit=None,
                source_name=source_name,
                source_url=source_url,
                status=ProvenanceStatus.VERIFIED,
                verified_at=now,
            ),
            "max_fuel_capacity_kg": _unknown("kg"),
            "max_takeoff_weight_kg": _unknown("kg"),
            "max_landing_weight_kg": _unknown("kg"),
            "cruise_speed_kts": _unknown("kt"),
            "max_range_nm": _unknown("NM"),
            "service_ceiling_ft": _unknown("ft"),
            "fuel_flow_cruise_kg_per_hour": _unknown("kg/hr"),
        },
    )


AIRCRAFT_CATALOGUE: list[CatalogueModel] = [
    # Airbus
    _entry("airbus-a320", "Airbus", "A320", "A320 Family", "Narrowbody", 2, "Turbofan", "Airbus Commercial Aircraft", "https://www.airbus.com/en/products-services/commercial-aircraft/passenger-aircraft/a320-family/a320neo"),
    _entry("airbus-a321", "Airbus", "A321", "A320 Family", "Narrowbody", 2, "Turbofan", "Airbus Commercial Aircraft", "https://www.airbus.com/en/products-services/commercial-aircraft/passenger-aircraft/a320-family/a321neo"),
    _entry("airbus-a330", "Airbus", "A330", "A330 Family", "Widebody", 2, "Turbofan", "Airbus Commercial Aircraft", "https://www.airbus.com/en/products-services/commercial-aircraft/passenger-aircraft/a330-family"),
    _entry("airbus-a350", "Airbus", "A350", "A350 Family", "Widebody", 2, "Turbofan", "Airbus Commercial Aircraft", "https://www.airbus.com/en/products-services/commercial-aircraft/passenger-aircraft/a350-family"),
    _entry("airbus-a380", "Airbus", "A380", "A380 Family", "Widebody", 4, "Turbofan", "Airbus Commercial Aircraft", "https://www.airbus.com/en/products-services/commercial-aircraft/passenger-aircraft/a380"),
    # Boeing
    _entry("boeing-737", "Boeing", "737", "737 Family", "Narrowbody", 2, "Turbofan", "Boeing Commercial Airplanes", "https://www.boeing.com/commercial/737max"),
    _entry("boeing-747", "Boeing", "747", "747 Family", "Widebody", 4, "Turbofan", "Boeing Commercial Airplanes", "https://www.boeing.com/commercial/747"),
    _entry("boeing-757", "Boeing", "757", "757 Family", "Narrowbody", 2, "Turbofan", "Boeing Historical Snapshot", "https://www.boeing.com/history"),
    _entry("boeing-767", "Boeing", "767", "767 Family", "Widebody", 2, "Turbofan", "Boeing Commercial Airplanes", "https://www.boeing.com/commercial/767"),
    _entry("boeing-777", "Boeing", "777", "777 Family", "Widebody", 2, "Turbofan", "Boeing Commercial Airplanes", "https://www.boeing.com/commercial/777"),
    _entry("boeing-787", "Boeing", "787", "787 Family", "Widebody", 2, "Turbofan", "Boeing Commercial Airplanes", "https://www.boeing.com/commercial/787"),
    # ATR
    _entry("atr-42", "ATR", "ATR 42", "ATR Family", "Turboprop", 2, "Turboprop", "ATR Aircraft", "https://www.atr-aircraft.com/our-aircraft/atr-42-600/"),
    _entry("atr-72", "ATR", "ATR 72", "ATR Family", "Turboprop", 2, "Turboprop", "ATR Aircraft", "https://www.atr-aircraft.com/our-aircraft/atr-72-600/"),
    # Embraer
    _entry("embraer-e170", "Embraer", "E170", "E-Jets", "Regional Jet", 2, "Turbofan", "Embraer Commercial Aviation", "https://www.embraercommercialaviation.com/commercial-jets/"),
    _entry("embraer-e175", "Embraer", "E175", "E-Jets", "Regional Jet", 2, "Turbofan", "Embraer Commercial Aviation", "https://www.embraercommercialaviation.com/commercial-jets/e175/"),
    _entry("embraer-e190", "Embraer", "E190", "E-Jets", "Regional Jet", 2, "Turbofan", "Embraer Commercial Aviation", "https://www.embraercommercialaviation.com/commercial-jets/e190/"),
    _entry("embraer-e195", "Embraer", "E195", "E-Jets", "Regional Jet", 2, "Turbofan", "Embraer Commercial Aviation", "https://www.embraercommercialaviation.com/commercial-jets/e195/"),
    # Cessna
    _entry("cessna-172", "Cessna", "172 Skyhawk", "Single-Engine Piston", "General Aviation", 1, "Piston", "Textron Aviation / Cessna", "https://cessna.txtav.com/en/piston/cessna-skyhawk"),
    _entry("cessna-208", "Cessna", "208 Caravan", "Utility Turboprop", "Turboprop", 1, "Turboprop", "Textron Aviation / Cessna", "https://cessna.txtav.com/en/turboprop/caravan"),
    # Beechcraft
    _entry("beechcraft-king-air", "Beechcraft", "King Air", "King Air Family", "Turboprop", 2, "Turboprop", "Textron Aviation / Beechcraft", "https://beechcraft.txtav.com/en/king-air-360"),
    # Bombardier / De Havilland Canada
    _entry("bombardier-crj", "Bombardier", "CRJ Series", "CRJ Family", "Regional Jet", 2, "Turbofan", "MHIRJ / Bombardier Heritage", "https://mhirj.com/"),
    _entry("bombardier-dash-8", "Bombardier", "Dash 8", "Dash 8 / Q-Series", "Turboprop", 2, "Turboprop", "De Havilland Canada", "https://dehavilland.com/en/aircraft/dash-8-400"),
]

_CATALOGUE_INDEX: dict[str, CatalogueModel] = {m.catalogue_id: m for m in AIRCRAFT_CATALOGUE}


def search_catalogue(
    *,
    q: str | None = None,
    manufacturer: str | None = None,
    category: str | None = None,
) -> list[CatalogueModel]:
    items = AIRCRAFT_CATALOGUE
    if manufacturer:
        mf = manufacturer.strip().lower()
        items = [m for m in items if mf in m.manufacturer.lower()]
    if category:
        cat = category.strip().lower()
        items = [m for m in items if cat in m.category.lower()]
    if q:
        term = q.strip().lower()
        items = [
            m
            for m in items
            if term in m.manufacturer.lower()
            or term in m.model.lower()
            or term in m.family.lower()
            or term in m.catalogue_id.lower()
        ]
    return items


def get_catalogue_model(catalogue_id: str) -> CatalogueModel | None:
    return _CATALOGUE_INDEX.get(catalogue_id.strip().lower())
