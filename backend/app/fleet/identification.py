"""Universal aircraft model identification & alias normalization (Phase 10F.2).

Distinguishes exact variants, aircraft families (ambiguous), aliases/ICAO type
designators, and unrecognized/custom models without silently guessing a variant.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.fleet.catalogue import AIRCRAFT_CATALOGUE


@dataclass(frozen=True)
class AliasRule:
    pattern: str
    manufacturer: str
    family: str
    model: str
    variant: str | None
    category: str
    engine_count: int | None = None
    engine_type: str | None = None
    catalogue_id: str | None = None
    wiki_title: str | None = None
    is_family_only: bool = False
    family_variants: tuple[str, ...] = ()


# High-signal ICAO type designators, manufacturer families, and common variants.
# Models NOT in this list are still accepted and forwarded to external lookup.
_RULES: list[AliasRule] = [
    # Airbus A320 / A321 / A330 / A350 / A380
    AliasRule(r"^a?350[-\s]?900$|^a359$|^airbus\s+a350[-\s]?900$", "Airbus", "A350 Family", "A350-900", "A350-900", "Widebody", 2, "Turbofan", "airbus-a350", "Airbus A350"),
    AliasRule(r"^a?350[-\s]?1000$|^a35k$|^airbus\s+a350[-\s]?1000$", "Airbus", "A350 Family", "A350-1000", "A350-1000", "Widebody", 2, "Turbofan", "airbus-a350", "Airbus A350"),
    AliasRule(r"^(airbus\s+)?a350$", "Airbus", "A350 Family", "A350", None, "Widebody", 2, "Turbofan", "airbus-a350", "Airbus A350", True, ("Airbus A350-900", "Airbus A350-1000")),
    AliasRule(r"^(airbus\s+)?a320neo$|^a20n$", "Airbus", "A320 Family", "A320neo", "A320neo", "Narrowbody", 2, "Turbofan", "airbus-a320", "Airbus A320neo family"),
    AliasRule(r"^(airbus\s+)?a320[-\s]?200$|^a320$", "Airbus", "A320 Family", "A320-200", "A320-200", "Narrowbody", 2, "Turbofan", "airbus-a320", "Airbus A320 family"),
    AliasRule(r"^(airbus\s+)?a321neo$|^a21n$", "Airbus", "A320 Family", "A321neo", "A321neo", "Narrowbody", 2, "Turbofan", "airbus-a321", "Airbus A320neo family"),
    AliasRule(r"^(airbus\s+)?a380[-\s]?800$|^a388$|^a380$", "Airbus", "A380 Family", "A380-800", "A380-800", "Widebody", 4, "Turbofan", "airbus-a380", "Airbus A380"),
    AliasRule(r"^(airbus\s+)?a330[-\s]?900(neo)?$|^a339$", "Airbus", "A330 Family", "A330-900", "A330-900", "Widebody", 2, "Turbofan", "airbus-a330", "Airbus A330neo"),
    AliasRule(r"^(airbus\s+)?a330[-\s]?300$|^a333$", "Airbus", "A330 Family", "A330-300", "A330-300", "Widebody", 2, "Turbofan", "airbus-a330", "Airbus A330"),
    AliasRule(r"^(airbus\s+)?a330$", "Airbus", "A330 Family", "A330", None, "Widebody", 2, "Turbofan", "airbus-a330", "Airbus A330", True, ("Airbus A330-200", "Airbus A330-300", "Airbus A330-900")),
    # Boeing 737 / 747 / 777 / 787
    AliasRule(r"^(boeing\s+)?(b)?737[-\s]?800$|^b738$", "Boeing", "737 Family", "737-800", "737-800", "Narrowbody", 2, "Turbofan", "boeing-737", "Boeing 737 Next Generation"),
    AliasRule(r"^(boeing\s+)?(b)?737\s*max\s*8$|^b38m$", "Boeing", "737 Family", "737 MAX 8", "737 MAX 8", "Narrowbody", 2, "Turbofan", "boeing-737", "Boeing 737 MAX"),
    AliasRule(r"^(boeing\s+)?(b)?737$", "Boeing", "737 Family", "737", None, "Narrowbody", 2, "Turbofan", "boeing-737", "Boeing 737", True, ("Boeing 737-800", "Boeing 737 MAX 8", "Boeing 737-900ER")),
    AliasRule(r"^(boeing\s+)?(b)?787[-\s]?8$|^b788$", "Boeing", "787 Family", "787-8", "787-8", "Widebody", 2, "Turbofan", "boeing-787", "Boeing 787 Dreamliner"),
    AliasRule(r"^(boeing\s+)?(b)?787[-\s]?9$|^b789$", "Boeing", "787 Family", "787-9", "787-9", "Widebody", 2, "Turbofan", "boeing-787", "Boeing 787 Dreamliner"),
    AliasRule(r"^(boeing\s+)?(b)?787[-\s]?10$|^b78x$", "Boeing", "787 Family", "787-10", "787-10", "Widebody", 2, "Turbofan", "boeing-787", "Boeing 787 Dreamliner"),
    AliasRule(r"^(boeing\s+)?(b)?787$", "Boeing", "787 Family", "787", None, "Widebody", 2, "Turbofan", "boeing-787", "Boeing 787 Dreamliner", True, ("Boeing 787-8", "Boeing 787-9", "Boeing 787-10")),
    AliasRule(r"^(boeing\s+)?(b)?777[-\s]?300er$|^b77w$", "Boeing", "777 Family", "777-300ER", "777-300ER", "Widebody", 2, "Turbofan", "boeing-777", "Boeing 777"),
    AliasRule(r"^(boeing\s+)?(b)?777$", "Boeing", "777 Family", "777", None, "Widebody", 2, "Turbofan", "boeing-777", "Boeing 777", True, ("Boeing 777-200ER", "Boeing 777-300ER")),
    AliasRule(r"^(boeing\s+)?(b)?747[-\s]?8$|^b748$", "Boeing", "747 Family", "747-8", "747-8", "Widebody", 4, "Turbofan", "boeing-747", "Boeing 747-8"),
    # Embraer E-Jets & E2
    AliasRule(r"^(embraer\s+)?e190[-\s]?e2$|^e290$", "Embraer", "E-Jet E2 Family", "E190-E2", "E190-E2", "Regional Jet", 2, "Turbofan", None, "Embraer E-Jet E2 family"),
    AliasRule(r"^(embraer\s+)?e195[-\s]?e2$|^e295$", "Embraer", "E-Jet E2 Family", "E195-E2", "E195-E2", "Regional Jet", 2, "Turbofan", None, "Embraer E-Jet E2 family"),
    AliasRule(r"^(embraer\s+)?e190$|^e190$", "Embraer", "E-Jets", "E190", "E190", "Regional Jet", 2, "Turbofan", "embraer-e190", "Embraer E-Jet family"),
    AliasRule(r"^(embraer\s+)?e175$|^e175$", "Embraer", "E-Jets", "E175", "E175", "Regional Jet", 2, "Turbofan", "embraer-e175", "Embraer E-Jet family"),
    # Cessna / Beechcraft / Pilatus
    AliasRule(r"^(cessna\s+)?c?172s$|^cessna\s+172s(\s+skyhawk)?$", "Cessna", "172 Skyhawk Family", "172S", "172S", "General Aviation", 1, "Piston", "cessna-172", "Cessna 172"),
    AliasRule(r"^(cessna\s+)?c?172r$", "Cessna", "172 Skyhawk Family", "172R", "172R", "General Aviation", 1, "Piston", "cessna-172", "Cessna 172"),
    AliasRule(r"^(cessna\s+)?c?172(\s+skyhawk)?$", "Cessna", "172 Skyhawk Family", "172", None, "General Aviation", 1, "Piston", "cessna-172", "Cessna 172", True, ("Cessna 172R", "Cessna 172S")),
    AliasRule(r"^(cessna\s+)?(c)?208b?(\s+caravan)?$", "Cessna", "208 Caravan Family", "208 Caravan", "208", "Turboprop", 1, "Turboprop", "cessna-208", "Cessna 208 Caravan"),
    AliasRule(r"^(pilatus\s+)?pc[-\s]?12(\s+ngx)?$", "Pilatus", "PC-12 Family", "PC-12", "PC-12", "Turboprop", 1, "Turboprop", None, "Pilatus PC-12"),
    # Business Jets & Military / Transport (outside the 22-entry catalogue)
    AliasRule(r"^(dassault\s+)?(falcon\s+)?8x$|^fa8x$|^dassault\s+falcon\s+8x$", "Dassault", "Falcon Family", "Falcon 8X", "8X", "Business Jet", 3, "Turbofan", None, "Dassault Falcon 7X"),
    AliasRule(r"^(dassault\s+)?(falcon\s+)?7x$|^fa7x$|^dassault\s+falcon\s+7x$", "Dassault", "Falcon Family", "Falcon 7X", "7X", "Business Jet", 3, "Turbofan", None, "Dassault Falcon 7X"),
    AliasRule(r"^(gulfstream\s+)?g650(er)?$|^glf6$", "Gulfstream", "G650 Family", "G650", "G650", "Business Jet", 2, "Turbofan", None, "Gulfstream G650"),
    AliasRule(r"^(lockheed(\s+martin)?\s+)?c[-\s]?130j(\s+super\s+hercules)?$", "Lockheed Martin", "C-130 Family", "C-130J", "C-130J", "Military Transport", 4, "Turboprop", None, "Lockheed Martin C-130J Super Hercules"),
    AliasRule(r"^(atr\s*)?72[-\s]?600$|^at76$", "ATR", "ATR 72 Family", "ATR 72-600", "ATR 72-600", "Turboprop", 2, "Turboprop", "atr-72", "ATR 72"),
    AliasRule(r"^(atr\s*)?42[-\s]?600$|^at46$", "ATR", "ATR 42 Family", "ATR 42-600", "ATR 42-600", "Turboprop", 2, "Turboprop", "atr-42", "ATR 42"),
    AliasRule(r"^(bombardier\s+|de\s+havilland\s+)?dash\s*8[-\s]?400$|^dh8d$|^q400$", "De Havilland Canada", "Dash 8 Family", "Dash 8-400", "Q400", "Turboprop", 2, "Turboprop", "bombardier-dash-8", "De Havilland Canada Dash 8"),
]

_KNOWN_MANUFACTURERS = [
    ("airbus", "Airbus"),
    ("boeing", "Boeing"),
    ("embraer", "Embraer"),
    ("cessna", "Cessna"),
    ("beechcraft", "Beechcraft"),
    ("bombardier", "Bombardier"),
    ("de havilland", "De Havilland Canada"),
    ("atr", "ATR"),
    ("dassault", "Dassault"),
    ("gulfstream", "Gulfstream"),
    ("pilatus", "Pilatus"),
    ("lockheed martin", "Lockheed Martin"),
    ("lockheed", "Lockheed Martin"),
    ("piper", "Piper"),
    ("cirrus", "Cirrus"),
    ("diamond", "Diamond"),
    ("learjet", "Learjet"),
    ("antonov", "Antonov"),
    ("ilyushin", "Ilyushin"),
    ("comac", "COMAC"),
    ("sukhoi", "Sukhoi"),
    ("mitsubishi", "Mitsubishi"),
]


@dataclass
class IdentificationResult:
    query: str
    status: Literal["identified", "ambiguous", "unknown"]
    manufacturer: str | None = None
    family: str | None = None
    model: str | None = None
    variant: str | None = None
    category: str = "Custom"
    engine_count: int | None = None
    engine_type: str | None = None
    catalogue_id: str | None = None
    wiki_title: str | None = None
    confidence: float = 0.0
    candidates: list[str] = field(default_factory=list)
    notes: str | None = None


def identify_aircraft_model(raw_query: str) -> IdentificationResult:
    """Parse and identify an aircraft query without guessing uncertain variants."""
    q = (raw_query or "").strip()
    if not q:
        return IdentificationResult(query="", status="unknown", notes="Empty aircraft query.")

    norm = re.sub(r"\s+", " ", q.lower()).strip()

    for rule in _RULES:
        if re.match(rule.pattern, norm, flags=re.IGNORECASE):
            if rule.is_family_only:
                return IdentificationResult(
                    query=q,
                    status="ambiguous",
                    manufacturer=rule.manufacturer,
                    family=rule.family,
                    model=rule.model,
                    variant=None,
                    category=rule.category,
                    engine_count=rule.engine_count,
                    engine_type=rule.engine_type,
                    catalogue_id=rule.catalogue_id,
                    wiki_title=rule.wiki_title,
                    confidence=0.65,
                    candidates=list(rule.family_variants),
                    notes=(
                        f"'{q}' matches the {rule.manufacturer} {rule.family}. "
                        "Select a specific variant before retrieving variant-specific specifications."
                    ),
                )
            return IdentificationResult(
                query=q,
                status="identified",
                manufacturer=rule.manufacturer,
                family=rule.family,
                model=rule.model,
                variant=rule.variant,
                category=rule.category,
                engine_count=rule.engine_count,
                engine_type=rule.engine_type,
                catalogue_id=rule.catalogue_id,
                wiki_title=rule.wiki_title,
                confidence=0.95,
                notes="Exact model/variant matched.",
            )

    # Check existing 22-entry catalogue for fuzzy/exact hits
    cat_hits = [
        m
        for m in AIRCRAFT_CATALOGUE
        if norm in f"{m.manufacturer} {m.model}".lower()
        or m.model.lower() in norm
    ]
    if len(cat_hits) == 1:
        m = cat_hits[0]
        return IdentificationResult(
            query=q,
            status="identified",
            manufacturer=m.manufacturer,
            family=m.family,
            model=m.model,
            variant=None,
            category=m.category,
            engine_count=m.engine_count,
            engine_type=m.engine_type,
            catalogue_id=m.catalogue_id,
            wiki_title=f"{m.manufacturer} {m.model}",
            confidence=0.75,
            notes="Matched local aircraft catalogue family; variant-specific values checked externally.",
        )

    # Generic fallback for arbitrary aircraft outside our alias list
    detected_mfg: str | None = None
    detected_model: str = q
    for prefix, canonical in _KNOWN_MANUFACTURERS:
        if norm.startswith(prefix + " "):
            detected_mfg = canonical
            detected_model = q[len(prefix) :].strip()
            break

    if detected_mfg and detected_model:
        return IdentificationResult(
            query=q,
            status="identified",
            manufacturer=detected_mfg,
            family=detected_model.split()[0],
            model=detected_model,
            variant=detected_model,
            category="Custom",
            wiki_title=f"{detected_mfg} {detected_model}",
            confidence=0.6,
            notes="Parsed manufacturer & model outside built-in catalogue; will query external reference.",
        )

    return IdentificationResult(
        query=q,
        status="unknown",
        model=q,
        category="Custom",
        wiki_title=q,
        confidence=0.25,
        notes="Not matched in built-in aliases. Attempting external lookup or configure manually.",
    )
