"""External reference provider using the public Wikipedia API (no API key).

Parses structured ``{{Aircraft specs}}`` templates AND variant-comparison
wikitables. Every extracted value is explicitly tagged ``EXTERNAL_REFERENCE``
(never ``VERIFIED_MANUFACTURER``) with direct article URL and retrieval time.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from app.aviation.cache import TTLCache
from app.fleet.identification import IdentificationResult
from app.fleet.specification_providers.base import (
    ProviderLookupResult,
    RetrievedSpecField,
    SpecificationProvider,
    SpecProvenance,
)

WIKI_API_URL = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "SkyGuard-Prototype/0.1 (educational aviation dispatch app)"

_wiki_cache = TTLCache(default_ttl=3600)


def _clean_wikitext(raw: str) -> str:
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", raw, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<ref[^/]*/>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.DOTALL)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\{\{convert\|([^|]+)\|([^|]+)\|[^}]*\}\}", r"\1 \2", s, flags=re.IGNORECASE)
    s = re.sub(r"\{\{[^}]*\}\}", "", s)
    s = re.sub(r"&nbsp;|\u00a0", " ", s)
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"'{2,}", "", s)
    s = s.replace("[[", "").replace("]]", "")
    return re.sub(r"\s+", " ", s).strip()


def _parse_first_number(text: str) -> float | None:
    if not text:
        return None
    cleaned = text.replace(",", "")
    m = re.search(r"(-?\d+(?:\.\d+)?)", cleaned)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def _convert_length_m(text: str) -> float | None:
    num = _parse_first_number(text)
    if num is None:
        return None
    low = text.lower()
    if " m" in low or low.endswith("m"):
        # If ft appears before m, grab the metric value explicitly
        m_met = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*m\b", low)
        if m_met:
            return round(float(m_met.group(1).replace(",", "")), 2)
        return round(num, 2)
    if "ft" in low:
        return round(num * 0.3048, 2)
    return None


def _convert_weight_kg(text: str) -> float | None:
    low = text.lower()
    m_kg = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*kg\b", low)
    if m_kg:
        return round(float(m_kg.group(1).replace(",", "")), 1)
    m_t = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:t|tonnes?)\b", low)
    if m_t:
        return round(float(m_t.group(1).replace(",", "")) * 1000.0, 1)
    m_lb = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*lb\b", low)
    if m_lb:
        return round(float(m_lb.group(1).replace(",", "")) * 0.453592, 1)
    return None


def _convert_speed_kt(text: str) -> float | None:
    low = text.lower()
    m_kt = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:kn|kt|kts|knots?)\b", low)
    if m_kt:
        return round(float(m_kt.group(1).replace(",", "")), 1)
    m_kmh = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*km/h\b", low)
    if m_kmh:
        return round(float(m_kmh.group(1).replace(",", "")) * 0.539957, 1)
    m_mph = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*mph\b", low)
    if m_mph:
        return round(float(m_mph.group(1).replace(",", "")) * 0.868976, 1)
    return None


def _convert_range_nm(text: str) -> float | None:
    low = text.lower()
    m_nm = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:nmi|nm)\b", low)
    if m_nm:
        return round(float(m_nm.group(1).replace(",", "")), 0)
    m_km = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*km\b", low)
    if m_km:
        return round(float(m_km.group(1).replace(",", "")) * 0.539957, 0)
    m_mi = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*mi\b", low)
    if m_mi:
        return round(float(m_mi.group(1).replace(",", "")) * 0.868976, 0)
    return None


def _convert_altitude_ft(text: str) -> float | None:
    low = text.lower()
    m_ft = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*ft\b", low)
    if m_ft:
        return round(float(m_ft.group(1).replace(",", "")), 0)
    m_fl = re.search(r"\bfl\s*(\d{2,3})\b", low)
    if m_fl:
        return float(int(m_fl.group(1)) * 100)
    m_m = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*m\b", low)
    if m_m:
        return round(float(m_m.group(1).replace(",", "")) * 3.28084, 0)
    return None


def _extract_aircraft_specs_template(wikitext: str) -> dict[str, str]:
    idx = wikitext.find("{{Aircraft specs")
    if idx < 0:
        idx = wikitext.lower().find("{{aircraft specs")
    if idx < 0:
        return {}
    chunk = wikitext[idx : idx + 6000]
    params: dict[str, str] = {}
    for line in chunk.splitlines():
        if line.strip().startswith("}}"):
            break
        m = re.match(r"^\|\s*([a-zA-Z0-9_? ]+?)\s*=\s*(.*)$", line)
        if m:
            k = m.group(1).strip().lower()
            v = _clean_wikitext(m.group(2))
            if v:
                params[k] = v
    return params


def _specs_from_template(
    params: dict[str, str],
    source_url: str,
    variant_label: str,
    now: datetime,
) -> dict[str, RetrievedSpecField]:
    out: dict[str, RetrievedSpecField] = {}

    def put(field: str, val: float | int | str | None, unit: str | None = None, note: str | None = None) -> None:
        if val is None or val == "":
            return
        out[field] = RetrievedSpecField(
            value=val,
            unit=unit,
            source_name="Wikipedia (External Reference)",
            source_url=source_url,
            status=SpecProvenance.EXTERNAL_REFERENCE,
            applicable_variant=variant_label,
            retrieved_at=now,
            note=note,
        )

    def _num(key: str) -> float | None:
        return _parse_first_number(params.get(key, ""))

    # Dimensions
    if _num("length m"):
        put("length_m", _num("length m"), "m")
    elif _num("length ft"):
        put("length_m", round((_num("length ft") or 0) * 0.3048, 2), "m")

    if _num("span m"):
        put("wingspan_m", _num("span m"), "m")
    elif _num("span ft"):
        put("wingspan_m", round((_num("span ft") or 0) * 0.3048, 2), "m")

    if _num("height m"):
        put("height_m", _num("height m"), "m")
    elif _num("height ft"):
        put("height_m", round((_num("height ft") or 0) * 0.3048, 2), "m")

    if _num("wing area sqm"):
        put("wing_area_m2", _num("wing area sqm"), "m²")
    elif _num("wing area sqft"):
        put("wing_area_m2", round((_num("wing area sqft") or 0) * 0.092903, 2), "m²")

    # Weights
    if _num("empty weight kg"):
        put("empty_weight_kg", _num("empty weight kg"), "kg")
    elif _num("empty weight lb"):
        put("empty_weight_kg", round((_num("empty weight lb") or 0) * 0.453592, 1), "kg")

    if _num("max takeoff weight kg"):
        put("max_takeoff_weight_kg", _num("max takeoff weight kg"), "kg")
    elif _num("max takeoff weight lb"):
        put("max_takeoff_weight_kg", round((_num("max takeoff weight lb") or 0) * 0.453592, 1), "kg")

    # Performance (strictly separating cruise vs max/Vne, range vs ferry)
    if _num("cruise speed kts"):
        put("cruise_speed_kts", _num("cruise speed kts"), "kt")
    elif _num("cruise speed kmh"):
        put("cruise_speed_kts", round((_num("cruise speed kmh") or 0) * 0.539957, 1), "kt")
    elif _num("cruise speed mph"):
        put("cruise_speed_kts", round((_num("cruise speed mph") or 0) * 0.868976, 1), "kt")

    if _num("max speed kts"):
        put("max_operating_speed_kts", _num("max speed kts"), "kt")
    elif _num("max speed kmh"):
        put("max_operating_speed_kts", round((_num("max speed kmh") or 0) * 0.539957, 1), "kt")

    if _num("range nmi"):
        put("max_range_nm", _num("range nmi"), "NM")
    elif _num("range km"):
        put("max_range_nm", round((_num("range km") or 0) * 0.539957, 0), "NM")
    elif _num("range miles"):
        put("max_range_nm", round((_num("range miles") or 0) * 0.868976, 0), "NM")

    if _num("ceiling ft"):
        put("service_ceiling_ft", _num("ceiling ft"), "ft")
    elif _num("ceiling m"):
        put("service_ceiling_ft", round((_num("ceiling m") or 0) * 3.28084, 0), "ft")

    # Engines
    if _num("eng1 number"):
        put("engine_count", int(_num("eng1 number") or 0), "engines")
    if params.get("eng1 name"):
        put("engine_model", params["eng1 name"])
    if params.get("eng1 type"):
        put("engine_type", params["eng1 type"])

    # Capacity (avoid matching numbers like '1-class', '120 hp', or crew counts)
    if params.get("capacity"):
        cap_raw = params["capacity"].strip().lower()
        word_map = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        lead_word = re.match(r"^(one|two|three|four|five|six)\b", cap_raw)
        lead_num = re.match(r"^(\d{1,3})\s*(?:passengers?|pax|seats?|people)?\b", cap_raw)
        if lead_word:
            put("passenger_capacity_typical", word_map[lead_word.group(1)], "pax", note=params["capacity"][:80])
        elif lead_num:
            n = int(lead_num.group(1))
            if 1 <= n <= 900:
                put("passenger_capacity_typical", n, "pax", note=params["capacity"][:80])

    # Fuel: preserve raw text if volume vs mass cannot be confirmed
    if params.get("fuel capacity"):
        fc_raw = params["fuel capacity"]
        w_kg = _convert_weight_kg(fc_raw)
        if w_kg is not None:
            put("max_fuel_capacity_kg", w_kg, "kg")
        else:
            put("fuel_capacity_note", fc_raw[:100], None, note="Source reports fuel volume/note; mass not assumed.")

    return out


def _specs_from_variant_tables(
    wikitext: str,
    variant: str,
    source_url: str,
    now: datetime,
) -> dict[str, RetrievedSpecField]:
    """Parse Wikipedia variant comparison wikitables matching the exact variant column."""
    if not variant:
        return {}
    out: dict[str, RetrievedSpecField] = {}
    var_low = variant.lower().strip()
    var_compact = re.sub(r"[^a-z0-9]", "", var_low)

    for table_match in re.finditer(r"\{\|[^\n]*wikitable.*?\|\}", wikitext, flags=re.DOTALL):
        table = table_match.group(0)
        rows = [r.strip() for r in re.split(r"\n\|-", table) if r.strip()]
        if len(rows) < 3:
            continue

        # Locate header row and column index matching exact variant
        headers: list[str] = []
        col_idx = -1
        for r in rows[:3]:
            cells = re.split(r"(?:\n!|!!)", r)
            if len(cells) < 2:
                continue
            cleaned_headers = [_clean_wikitext(c.lstrip("!")) for c in cells]
            for i, h in enumerate(cleaned_headers):
                if i == 0:
                    continue
                h_low = h.lower()
                h_compact = re.sub(r"[^a-z0-9]", "", h_low)
                if var_low in h_low or (len(var_compact) >= 2 and var_compact in h_compact):
                    # Guard against matching e.g. '787-8' when searching '787-9'
                    headers = cleaned_headers
                    col_idx = i
                    break
            if col_idx > 0:
                break

        if col_idx < 1:
            continue

        def put(field: str, val: float | int | str | None, unit: str | None = None) -> None:
            if val is None or val == "" or field in out:
                return
            out[field] = RetrievedSpecField(
                value=val,
                unit=unit,
                source_name="Wikipedia (External Reference)",
                source_url=source_url,
                status=SpecProvenance.EXTERNAL_REFERENCE,
                applicable_variant=headers[col_idx],
                retrieved_at=now,
            )

        for r in rows[1:]:
            raw_cells = re.split(r"(?:\n\||\|\|)", "\n" + r)
            raw_cells = [c.strip() for c in raw_cells if c.strip()]
            if len(raw_cells) <= col_idx:
                continue
            label = _clean_wikitext(raw_cells[0].lstrip("|!").split("|")[-1]).lower()
            val_txt = _clean_wikitext(raw_cells[col_idx].lstrip("|!").split("|")[-1])
            if not label or not val_txt:
                continue

            if "mtow" in label or "max takeoff" in label or "maximum takeoff" in label:
                put("max_takeoff_weight_kg", _convert_weight_kg(val_txt), "kg")
            elif "mlw" in label or "max landing" in label or "maximum landing" in label:
                put("max_landing_weight_kg", _convert_weight_kg(val_txt), "kg")
            elif "oew" in label or "operating empty" in label or "empty weight" in label:
                put("empty_weight_kg", _convert_weight_kg(val_txt), "kg")
            elif "mzfw" in label or "zero fuel" in label:
                put("max_zero_fuel_weight_kg", _convert_weight_kg(val_txt), "kg")
            elif "overall length" in label or label == "length":
                put("length_m", _convert_length_m(val_txt), "m")
            elif "wingspan" in label or label == "span":
                put("wingspan_m", _convert_length_m(val_txt), "m")
            elif "height" in label and "tail" in label or label == "height":
                put("height_m", _convert_length_m(val_txt), "m")
            elif "cruise" in label and "speed" in label:
                put("cruise_speed_kts", _convert_speed_kt(val_txt), "kt")
            elif ("max" in label or "mmo" in label) and "speed" in label:
                put("max_operating_speed_kts", _convert_speed_kt(val_txt), "kt")
            elif label == "range" or ("range" in label and "ferry" not in label):
                put("max_range_nm", _convert_range_nm(val_txt), "NM")
            elif "ceiling" in label:
                put("service_ceiling_ft", _convert_altitude_ft(val_txt), "ft")
            elif "fuel" in label and "capacity" in label:
                w = _convert_weight_kg(val_txt)
                if w is not None:
                    put("max_fuel_capacity_kg", w, "kg")
            elif "engine" in label and "model" not in label and "thrust" not in label:
                put("engine_model", val_txt[:100])
            elif ("seating" in label or "passengers" in label) and "class" not in label[:5]:
                lead_num = re.search(r"\b(\d{2,3})\b", val_txt)
                if lead_num:
                    n = int(lead_num.group(1))
                    if 10 <= n <= 900:
                        if "max" in label:
                            put("passenger_capacity_max", n, "pax")
                        else:
                            put("passenger_capacity_typical", n, "pax")

        if out:
            break

    return out


class WikimediaSpecificationProvider(SpecificationProvider):
    name = "wikimedia_external_reference"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def lookup(self, identified: IdentificationResult) -> ProviderLookupResult:
        now = datetime.now(tz=timezone.utc)
        search_title = identified.wiki_title or " ".join(
            p for p in [identified.manufacturer, identified.model] if p
        ).strip()
        if not search_title:
            return ProviderLookupResult(
                provider_name=self.name,
                status="not_found",
                message="No aircraft name available for external lookup.",
                retrieved_at=now,
            )

        cache_key = f"wiki_spec:{search_title.lower()}:{(identified.variant or '').lower()}"
        cached = _wiki_cache.get(cache_key)
        if cached is not None:
            return ProviderLookupResult(**cached)

        try:
            async with httpx.AsyncClient(
                timeout=8.0,
                transport=self._transport,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                # 1. Resolve exact Wikipedia page title
                s_resp = await client.get(
                    WIKI_API_URL,
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": f"{search_title} aircraft",
                        "srlimit": 3,
                        "format": "json",
                    },
                )
                if s_resp.status_code == 429:
                    return ProviderLookupResult(
                        provider_name=self.name,
                        status="rate_limited",
                        source_name="Wikipedia",
                        message="Wikipedia API rate limit reached.",
                        retrieved_at=now,
                    )
                s_resp.raise_for_status()
                hits = (s_resp.json().get("query") or {}).get("search") or []
                if not hits:
                    return ProviderLookupResult(
                        provider_name=self.name,
                        status="not_found",
                        source_name="Wikipedia",
                        message=f"No Wikipedia aircraft article found for '{search_title}'.",
                        retrieved_at=now,
                    )

                title = identified.wiki_title if identified.wiki_title else hits[0]["title"]
                # 2. Fetch wikitext for structured specs parsing
                p_resp = await client.get(
                    WIKI_API_URL,
                    params={
                        "action": "query",
                        "prop": "revisions",
                        "rvprop": "content",
                        "rvslots": "main",
                        "redirects": 1,
                        "titles": title,
                        "format": "json",
                    },
                )
                if p_resp.status_code == 429:
                    return ProviderLookupResult(
                        provider_name=self.name,
                        status="rate_limited",
                        source_name="Wikipedia",
                        message="Wikipedia API rate limit reached.",
                        retrieved_at=now,
                    )
                p_resp.raise_for_status()
                pages = (p_resp.json().get("query") or {}).get("pages") or {}
                page = next(iter(pages.values()), {})
                revs = page.get("revisions") or []
                if not revs:
                    # Fallback to first search hit if preferred wiki_title missed
                    if hits[0]["title"] != title:
                        title = hits[0]["title"]
                        p2 = await client.get(
                            WIKI_API_URL,
                            params={
                                "action": "query",
                                "prop": "revisions",
                                "rvprop": "content",
                                "rvslots": "main",
                                "redirects": 1,
                                "titles": title,
                                "format": "json",
                            },
                        )
                        p2.raise_for_status()
                        page = next(iter(((p2.json().get("query") or {}).get("pages") or {}).values()), {})
                        revs = page.get("revisions") or []
                    if not revs:
                        return ProviderLookupResult(
                            provider_name=self.name,
                            status="not_found",
                            source_name="Wikipedia",
                            message=f"Article content unavailable for '{title}'.",
                            retrieved_at=now,
                        )

                actual_title = page.get("title") or title
                wikitext = ((revs[0].get("slots") or {}).get("main") or {}).get("*") or ""
                source_url = f"https://en.wikipedia.org/wiki/{quote(actual_title.replace(' ', '_'))}"
        except Exception as exc:
            return ProviderLookupResult(
                provider_name=self.name,
                status="unavailable",
                source_name="Wikipedia",
                message=f"External reference unavailable ({type(exc).__name__}).",
                retrieved_at=now,
            )

        variant_label = identified.variant or identified.model or actual_title
        specs: dict[str, RetrievedSpecField] = {}

        # Prefer exact variant table when looking up a specific variant in a family article
        if identified.variant:
            specs.update(_specs_from_variant_tables(wikitext, identified.variant, source_url, now))

        # Fill remaining fields from {{Aircraft specs}} template if article uses it
        tpl = _extract_aircraft_specs_template(wikitext)
        if tpl:
            tpl_specs = _specs_from_template(tpl, source_url, actual_title, now)
            for k, sf in tpl_specs.items():
                if k not in specs:
                    specs[k] = sf

        status = "ok" if len(specs) >= 4 else ("partial" if specs else "not_found")
        msg = (
            f"Retrieved {len(specs)} external reference field(s) from '{actual_title}'."
            if specs
            else f"Article '{actual_title}' found, but no parseable variant specifications matched."
        )
        result = ProviderLookupResult(
            provider_name=self.name,
            status=status,
            source_name="Wikipedia (External Reference)",
            source_url=source_url,
            message=msg,
            specs=specs,
            retrieved_at=now,
        )
        _wiki_cache.set(cache_key, result.model_dump())
        return result
