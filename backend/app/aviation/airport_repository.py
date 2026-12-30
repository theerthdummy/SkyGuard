"""Local OurAirports reference dataset repository.

Loads normalized airport and runway records from CSV files placed in
`data/airports/` (`airports.csv` and optionally `runways.csv`).
Never fabricates airport positions when datasets are absent.
"""

import csv
import math
from pathlib import Path

from app.aviation.schemas import Airport, AirportListResponse, ProviderStatus, Runway

EARTH_RADIUS_NM = 3440.065


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in nautical miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return round(2 * EARTH_RADIUS_NM * math.asin(math.sqrt(a)), 1)


class AirportRepository:
    """In-memory index over local OurAirports CSV reference datasets."""

    def __init__(self, data_dir: Path | str) -> None:
        self.data_dir = Path(data_dir)
        self._airports_by_icao: dict[str, Airport] = {}
        self._iata_to_icao: dict[str, str] = {}
        self._loaded = False
        self.load()

    @property
    def is_loaded(self) -> bool:
        return self._loaded and len(self._airports_by_icao) > 0

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            name="ourairports",
            configured=self.is_loaded,
            status="loaded" if self.is_loaded else "dataset_missing",
            details={
                "data_dir": str(self.data_dir),
                "airport_count": len(self._airports_by_icao),
                "reference_only": True,
                "expected_files": ["airports.csv", "runways.csv (optional)"],
            },
        )

    def load(self) -> None:
        """Load OurAirports CSV files if present in data_dir."""
        self._airports_by_icao.clear()
        self._iata_to_icao.clear()
        self._loaded = False

        airports_csv = self.data_dir / "airports.csv"
        if not airports_csv.exists():
            return

        runways_by_icao: dict[str, list[Runway]] = {}
        runways_csv = self.data_dir / "runways.csv"
        if runways_csv.exists():
            with runways_csv.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    ident = (row.get("airport_ident") or "").strip().upper()
                    if not ident:
                        continue
                    length_ft = (
                        int(row["length_ft"])
                        if row.get("length_ft") and row["length_ft"].isdigit()
                        else None
                    )
                    width_ft = (
                        int(row["width_ft"])
                        if row.get("width_ft") and row["width_ft"].isdigit()
                        else None
                    )
                    runways_by_icao.setdefault(ident, []).append(
                        Runway(
                            runway_id=row.get("id") or None,
                            length_ft=length_ft,
                            width_ft=width_ft,
                            surface=row.get("surface") or None,
                            lighted=(row.get("lighted") == "1")
                            if row.get("lighted") in ("0", "1")
                            else None,
                            closed=(row.get("closed") == "1")
                            if row.get("closed") in ("0", "1")
                            else None,
                            le_ident=row.get("le_ident") or None,
                            he_ident=row.get("he_ident") or None,
                        )
                    )

        with airports_csv.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                icao = (row.get("ident") or "").strip().upper()
                name = (row.get("name") or "").strip()
                lat_raw = row.get("latitude_deg")
                lon_raw = row.get("longitude_deg")
                if not icao or not name or not lat_raw or not lon_raw:
                    continue
                try:
                    lat = float(lat_raw)
                    lon = float(lon_raw)
                    elev = (
                        float(row["elevation_ft"])
                        if row.get("elevation_ft") not in (None, "")
                        else None
                    )
                except ValueError:
                    continue

                iata = (row.get("iata_code") or "").strip().upper() or None
                airport = Airport(
                    icao=icao,
                    iata=iata,
                    name=name,
                    latitude=lat,
                    longitude=lon,
                    elevation=elev,
                    municipality=(row.get("municipality") or "").strip() or None,
                    country=(row.get("iso_country") or "").strip().upper() or None,
                    runways=runways_by_icao.get(icao, []),
                    source="ourairports_reference",
                    reference_only=True,
                )
                self._airports_by_icao[icao] = airport
                if iata:
                    self._iata_to_icao[iata] = icao

        self._loaded = True

    def get_by_identifier(self, identifier: str) -> Airport | None:
        code = identifier.strip().upper()
        if code in self._airports_by_icao:
            return self._airports_by_icao[code]
        mapped_icao = self._iata_to_icao.get(code)
        return self._airports_by_icao.get(mapped_icao) if mapped_icao else None

    def list_airports(
        self,
        q: str | None = None,
        lamin: float | None = None,
        lomin: float | None = None,
        lamax: float | None = None,
        lomax: float | None = None,
        limit: int = 200,
    ) -> AirportListResponse:
        if not self.is_loaded:
            return AirportListResponse(
                airports=[],
                count=0,
                dataset_loaded=False,
                message=(
                    "OurAirports dataset not loaded. Place airports.csv "
                    "(and optionally runways.csv) in data/airports/."
                ),
            )

        query = (q or "").strip().upper()
        has_bbox = all(v is not None for v in (lamin, lomin, lamax, lomax))
        matches: list[Airport] = []

        for airport in self._airports_by_icao.values():
            if has_bbox and not (
                lamin <= airport.latitude <= lamax
                and lomin <= airport.longitude <= lomax
            ):
                continue
            if query:
                haystack = f"{airport.icao} {airport.iata or ''} {airport.name} {airport.municipality or ''}".upper()
                if query not in haystack:
                    continue
            matches.append(airport)
            if len(matches) >= limit:
                break

        return AirportListResponse(
            airports=matches,
            count=len(matches),
            dataset_loaded=True,
        )

    def find_nearby(
        self, identifier: str, radius_nm: float = 250.0, limit: int = 20
    ) -> AirportListResponse:
        if not self.is_loaded:
            return AirportListResponse(
                airports=[],
                count=0,
                dataset_loaded=False,
                message="OurAirports dataset not loaded.",
            )

        origin = self.get_by_identifier(identifier)
        if origin is None:
            return AirportListResponse(
                airports=[],
                count=0,
                dataset_loaded=True,
                message=f"Airport '{identifier.upper()}' not found in dataset.",
            )

        candidates: list[Airport] = []
        for airport in self._airports_by_icao.values():
            if airport.icao == origin.icao:
                continue
            dist = haversine_nm(
                origin.latitude,
                origin.longitude,
                airport.latitude,
                airport.longitude,
            )
            if dist <= radius_nm:
                candidates.append(airport.model_copy(update={"distance_nm": dist}))

        candidates.sort(key=lambda a: a.distance_nm or 0.0)
        selected = candidates[:limit]
        return AirportListResponse(
            airports=selected,
            count=len(selected),
            dataset_loaded=True,
        )
