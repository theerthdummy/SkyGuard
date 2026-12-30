"""Provenance and transparency helpers for diversion analyses."""

from app.diversion.models import CandidateEvaluation


def collect_provenance(
    aircraft_source: str,
    candidates: list[CandidateEvaluation],
    *,
    used_weather: bool,
    used_fuel: bool,
) -> list[str]:
    sources = [f"aircraft_state:{aircraft_source}", "airport_db:ourairports", "navigation:great_circle"]
    if used_fuel:
        sources.append("fuel_engine:constant_cruise_estimate")
    if used_weather or any(c.weather.status != "UNAVAILABLE" for c in candidates):
        sources.append("weather:aviationweather.gov")
    return sorted(set(sources))
