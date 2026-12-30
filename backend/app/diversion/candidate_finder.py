"""Airport candidate discovery using existing OurAirports DB & great-circle math."""

from app.aviation.geo import (
    great_circle_distance_nm,
    initial_bearing_deg,
    interpolate_great_circle,
)
from app.database.airport_db_repository import AirportDBRepository
from app.diversion.models import (
    AircraftStateSnapshot,
    CandidateEvaluation,
    CandidateRunwayInfo,
)


def _relative_position(heading_deg: float | None, bearing_deg: float) -> str:
    if heading_deg is None:
        return "UNKNOWN"
    diff = abs(((bearing_deg - heading_deg + 540.0) % 360.0) - 180.0)
    if diff <= 60.0:
        return "AHEAD"
    if diff <= 120.0:
        return "ABEAM"
    return "BEHIND"


def find_candidates(
    snapshot: AircraftStateSnapshot,
    airport_repo: AirportDBRepository,
    *,
    radius_nm: float = 300.0,
    max_candidates: int = 6,
) -> list[CandidateEvaluation]:
    """Return real OurAirports candidates with valid coordinates and runway metadata."""
    if (
        snapshot.latitude is None
        or snapshot.longitude is None
        or not (-90.0 <= snapshot.latitude <= 90.0)
        or not (-180.0 <= snapshot.longitude <= 180.0)
    ):
        return []

    if not airport_repo.is_available:
        return []

    nearby = airport_repo.find_nearby(
        lat=snapshot.latitude,
        lon=snapshot.longitude,
        radius_nm=radius_nm,
        airport_type="large_airport,medium_airport",
        limit=max_candidates * 2,
    )

    candidates: list[CandidateEvaluation] = []
    for ap in nearby.items:
        if (
            ap.latitude is None
            or ap.longitude is None
            or not (-90.0 <= ap.latitude <= 90.0)
            or not (-180.0 <= ap.longitude <= 180.0)
        ):
            continue
        # Exclude departure airport only if already very close to origin? Keep it as
        # a valid emergency return-to-origin option if distance >= 0, skip current dest.
        dist_nm = great_circle_distance_nm(
            snapshot.latitude, snapshot.longitude, ap.latitude, ap.longitude
        )
        brg = initial_bearing_deg(
            snapshot.latitude, snapshot.longitude, ap.latitude, ap.longitude
        )
        segs = interpolate_great_circle(
            snapshot.latitude, snapshot.longitude, ap.latitude, ap.longitude
        )
        geom = (
            {"type": "LineString", "coordinates": segs[0]}
            if len(segs) == 1
            else {"type": "MultiLineString", "coordinates": segs}
        )

        detail = airport_repo.get_airport_detail(ap.ident)
        runways: list[CandidateRunwayInfo] = []
        if detail and detail.runways:
            for r in detail.runways[:4]:
                desig = (
                    f"{r.low_end_ident}/{r.high_end_ident}"
                    if r.low_end_ident and r.high_end_ident
                    else r.low_end_ident or r.high_end_ident
                )
                runways.append(
                    CandidateRunwayInfo(
                        designator=desig,
                        length_ft=r.length_ft,
                        width_ft=r.width_ft,
                        surface=r.surface,
                        lighted=r.lighted,
                        closed=r.closed,
                    )
                )

        candidates.append(
            CandidateEvaluation(
                ident=ap.ident,
                icao_code=ap.icao_code,
                iata_code=ap.iata_code,
                name=ap.name,
                airport_type=ap.type,
                latitude=ap.latitude,
                longitude=ap.longitude,
                distance_nm=round(dist_nm, 2),
                bearing_deg=round(brg, 1),
                position_relative=_relative_position(snapshot.heading_deg, brg),
                has_runway_data=len(runways) > 0,
                runway_summary=runways,
                operational_availability="UNKNOWN",
                route_geojson=geom,
            )
        )
        if len(candidates) >= max_candidates:
            break

    return candidates
