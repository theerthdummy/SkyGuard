"""Orchestration service for Phase 8 Weather Intelligence."""

import logging
from datetime import datetime, timezone

from app.aviation.cache import TTLCache
from app.database.airport_db_repository import AirportDBRepository
from app.weather.models import (
    AirportWeatherSummary,
    FreshnessStatus,
    RouteWeatherAssessmentRequest,
    RouteWeatherAssessmentResponse,
    WeatherAdvisory,
    WeatherForecast,
    WeatherFreshness,
    WeatherObservation,
    WeatherStatusResponse,
    WeatherThresholds,
)
from app.weather.providers.aviation_weather import AviationWeatherProvider
from app.weather.providers.base import WeatherProvider
from app.weather.repository import WeatherRepository
from app.weather.route_analyzer import analyze_route_weather

logger = logging.getLogger(__name__)


class WeatherIntelligenceService:
    """Caches, persists, normalizes, and evaluates aviation weather safely."""

    def __init__(
        self,
        provider: WeatherProvider | None = None,
        repository: WeatherRepository | None = None,
        airport_repo: AirportDBRepository | None = None,
        cache_ttl_seconds: int = 120,
        thresholds: WeatherThresholds | None = None,
    ) -> None:
        self.thresholds = thresholds or WeatherThresholds()
        self.provider = provider or AviationWeatherProvider(thresholds=self.thresholds)
        self.repository = repository or WeatherRepository()
        self.airport_repo = airport_repo or AirportDBRepository()
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cache = TTLCache(default_ttl=cache_ttl_seconds)
        self._last_error: str | None = None

    def get_status(self) -> WeatherStatusResponse:
        return WeatherStatusResponse(
            provider=self.provider.name,
            configured=True,
            status="degraded" if self._last_error else "available",
            cache_ttl_seconds=self.cache_ttl_seconds,
            cache_entries=self._cache.size(),
            stored_observations=self.repository.count_observations(),
            stored_advisories=self.repository.count_advisories(),
            last_error=self._last_error,
        )

    def _resolve_station_id(self, airport_ident: str) -> str | None:
        code = airport_ident.strip().upper()
        if not code:
            return None
        if self.airport_repo.is_available:
            detail = self.airport_repo.get_airport_detail(code)
            if detail is not None:
                return (detail.airport.icao_code or detail.airport.ident).upper()
        return code if len(code) == 4 and code.isalpha() else None

    async def get_metar(self, station_id: str) -> tuple[WeatherObservation | None, str | None, bool]:
        st = station_id.strip().upper()
        cache_key = f"wx:metar:{st}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached, None, True
        obs_list, err = await self.provider.fetch_metar([st])
        self._last_error = err
        if err is not None:
            return None, err, False
        if obs_list:
            self.repository.save_observations(obs_list)
            self._cache.set(cache_key, obs_list[0])
            return obs_list[0], None, False
        return None, None, False

    async def get_taf(self, station_id: str) -> tuple[WeatherForecast | None, str | None, bool]:
        st = station_id.strip().upper()
        cache_key = f"wx:taf:{st}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached, None, True
        fc_list, err = await self.provider.fetch_taf([st])
        self._last_error = err
        if err is not None:
            return None, err, False
        if fc_list:
            self._cache.set(cache_key, fc_list[0])
            return fc_list[0], None, False
        return None, None, False

    async def get_advisories(
        self, *, hazard: str | None = None
    ) -> tuple[list[WeatherAdvisory], str | None, bool]:
        cache_key = f"wx:adv:{hazard or 'all'}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached, None, True
        advs, err = await self.provider.fetch_advisories(hazard=hazard)
        self._last_error = err
        if err is not None:
            return [], err, False
        if advs:
            self.repository.save_advisories(advs)
        self._cache.set(cache_key, advs)
        return advs, None, False

    async def get_airport_weather(self, airport_ident: str) -> AirportWeatherSummary:
        ident = airport_ident.strip().upper()
        station = self._resolve_station_id(ident)
        if not station:
            return AirportWeatherSummary(
                airport_ident=ident,
                station_id=None,
                station_matched=False,
                status="unavailable",
                message=f"No reporting ICAO station matched for '{ident}'.",
            )

        metar, m_err, m_cached = await self.get_metar(station)
        taf, t_err, t_cached = await self.get_taf(station)
        if metar is None and taf is None:
            status_str = m_err or t_err or "unavailable"
            msg = (
                f"Weather provider returned '{status_str}' for {station}."
                if (m_err or t_err)
                else f"No METAR or TAF currently reported for {station}."
            )
            return AirportWeatherSummary(
                airport_ident=ident,
                station_id=station,
                station_matched=True,
                status=status_str,
                message=msg,
                freshness=WeatherFreshness(
                    status=FreshnessStatus.UNAVAILABLE,
                    reason=msg,
                ),
            )

        fresh = (
            metar.freshness
            if metar and metar.freshness
            else taf.freshness
            if taf and taf.freshness
            else WeatherFreshness(status=FreshnessStatus.UNAVAILABLE)
        )
        return AirportWeatherSummary(
            airport_ident=ident,
            station_id=station,
            station_matched=True,
            status="ok",
            metar=metar,
            taf=taf,
            freshness=fresh,
            cached=(m_cached and t_cached),
        )

    async def assess_route(
        self, req: RouteWeatherAssessmentRequest
    ) -> RouteWeatherAssessmentResponse:
        corridor = req.corridor_width_nm or self.thresholds.corridor_width_nm
        airport_idents: list[str] = []
        for code in [req.origin_icao, req.destination_icao, *req.alternate_icaos]:
            if code and code.upper() not in airport_idents:
                airport_idents.append(code.upper())

        airport_wx: dict[str, AirportWeatherSummary] = {}
        for code in airport_idents:
            airport_wx[code] = await self.get_airport_weather(code)

        advisories, adv_err, _ = await self.get_advisories()

        route_coords = list(req.route_coordinates)
        if not route_coords and req.aircraft_position:
            route_coords = [req.aircraft_position]

        findings, intersecting, overall = analyze_route_weather(
            route_coords=route_coords,
            airport_weather=airport_wx,
            advisories=advisories,
            corridor_width_nm=corridor,
            thresholds=self.thresholds,
        )

        return RouteWeatherAssessmentResponse(
            aircraft_id=req.aircraft_id,
            origin_icao=req.origin_icao,
            destination_icao=req.destination_icao,
            corridor_width_nm=corridor,
            overall_severity=overall,
            findings=findings,
            airport_weather=airport_wx,
            advisories_checked=len(advisories),
            advisories_intersecting=intersecting,
            provider_status="degraded" if adv_err else "available",
        )

    def get_historical_weather(
        self, station_id: str, target_time: datetime
    ) -> WeatherObservation | None:
        return self.repository.get_historical_observation(station_id, target_time)
