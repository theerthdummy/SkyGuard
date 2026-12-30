"""AviationWeather.gov API client for METAR, TAF, and SIGMET retrieval."""

import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.aviation.cache import TTLCache
from app.aviation.schemas import (
    ProviderStatus,
    SigmetAdvisory,
    SigmetResponse,
    TafForecast,
    TafResponse,
    WeatherObservation,
    WeatherResponse,
)

logger = logging.getLogger(__name__)


def _parse_dt(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        try:
            normalized = value.replace("Z", "+00:00")
            dt = datetime.fromisoformat(normalized)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


class AviationWeatherClient:
    """Async client for AviationWeather.gov REST API."""

    def __init__(
        self,
        base_url: str = "https://aviationweather.gov/api/data",
        cache_ttl_seconds: int = 120,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self._cache = TTLCache(default_ttl=cache_ttl_seconds)

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            name="aviationweather",
            configured=True,
            status="available",
            cache_ttl_seconds=self.cache_ttl_seconds,
            details={
                "base_url": self.base_url,
                "products": ["metar", "taf", "sigmets"],
                "cache_entries": self._cache.size(),
                "note": "Coverage varies by product and station.",
            },
        )

    async def _get_json(
        self, path: str, params: dict[str, Any]
    ) -> tuple[list[dict[str, Any]] | None, str | None]:
        """Fetch JSON array from AviationWeather.gov, normalizing errors."""
        url = f"{self.base_url}/{path.lstrip('/')}"
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            transport=self._transport,
            headers={"User-Agent": "SkyGuard-Prototype/0.1 (educational)"},
        ) as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 204:
                return [], None
            if resp.status_code == 429:
                return None, "rate_limited"
            resp.raise_for_status()
            data = resp.json()
            return (data if isinstance(data, list) else []), None

    async def get_metar(
        self, ids: str | None = None, bbox: str | None = None
    ) -> WeatherResponse:
        params: dict[str, Any] = {"format": "json"}
        if ids:
            params["ids"] = ids.upper().replace(" ", "")
        if bbox:
            params["bbox"] = bbox

        cache_key = f"metar:{params.get('ids')}:{params.get('bbox')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached.model_copy(update={"cached": True, "status": "cached"})

        now_utc = datetime.now(tz=timezone.utc)
        if not ids and not bbox:
            return WeatherResponse(
                observations=[],
                count=0,
                status="empty",
                retrieved_at=now_utc,
                message="Provide airport ICAO 'ids' (e.g., VOHS,VIDP) or 'bbox'.",
            )

        try:
            raw_list, err = await self._get_json("metar", params)
            if err == "rate_limited":
                return WeatherResponse(
                    status="rate_limited",
                    retrieved_at=now_utc,
                    message="AviationWeather.gov rate limit reached.",
                )
        except Exception as exc:
            logger.warning("METAR retrieval failed: %s", exc)
            return WeatherResponse(
                status="error",
                retrieved_at=now_utc,
                message=f"METAR retrieval error: {type(exc).__name__}",
            )

        observations: list[WeatherObservation] = []
        for item in raw_list or []:
            station = item.get("icaoId") or item.get("station_id")
            if not station:
                continue
            observations.append(
                WeatherObservation(
                    station_id=str(station).upper(),
                    observation_time=_parse_dt(
                        item.get("reportTime") or item.get("obsTime")
                    ),
                    metar=item.get("rawOb") or item.get("raw_text"),
                    temperature=item.get("temp"),
                    wind_speed=item.get("wspd"),
                    wind_direction=item.get("wdir"),
                    visibility=item.get("visib"),
                    source="aviationweather.gov",
                )
            )

        result = WeatherResponse(
            observations=observations,
            count=len(observations),
            status="ok" if observations else "empty",
            retrieved_at=now_utc,
        )
        self._cache.set(cache_key, result)
        return result

    async def get_taf(
        self, ids: str | None = None, bbox: str | None = None
    ) -> TafResponse:
        params: dict[str, Any] = {"format": "json"}
        if ids:
            params["ids"] = ids.upper().replace(" ", "")
        if bbox:
            params["bbox"] = bbox

        cache_key = f"taf:{params.get('ids')}:{params.get('bbox')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached.model_copy(update={"cached": True, "status": "cached"})

        now_utc = datetime.now(tz=timezone.utc)
        if not ids and not bbox:
            return TafResponse(
                forecasts=[],
                count=0,
                status="empty",
                retrieved_at=now_utc,
                message="Provide airport ICAO 'ids' or 'bbox'.",
            )

        try:
            raw_list, err = await self._get_json("taf", params)
            if err == "rate_limited":
                return TafResponse(
                    status="rate_limited",
                    retrieved_at=now_utc,
                    message="AviationWeather.gov rate limit reached.",
                )
        except Exception as exc:
            logger.warning("TAF retrieval failed: %s", exc)
            return TafResponse(
                status="error",
                retrieved_at=now_utc,
                message=f"TAF retrieval error: {type(exc).__name__}",
            )

        forecasts: list[TafForecast] = []
        for item in raw_list or []:
            station = item.get("icaoId") or item.get("station_id")
            if not station:
                continue
            forecasts.append(
                TafForecast(
                    station_id=str(station).upper(),
                    issue_time=_parse_dt(item.get("issueTime")),
                    valid_from=_parse_dt(item.get("validTimeFrom")),
                    valid_to=_parse_dt(item.get("validTimeTo")),
                    raw_taf=item.get("rawTAF") or item.get("raw_text"),
                    source="aviationweather.gov",
                )
            )

        result = TafResponse(
            forecasts=forecasts,
            count=len(forecasts),
            status="ok" if forecasts else "empty",
            retrieved_at=now_utc,
        )
        self._cache.set(cache_key, result)
        return result

    async def get_sigmets(self, bbox: str | None = None) -> SigmetResponse:
        params: dict[str, Any] = {"format": "json"}
        if bbox:
            params["bbox"] = bbox

        cache_key = f"sigmets:{params.get('bbox')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached.model_copy(update={"cached": True, "status": "cached"})

        now_utc = datetime.now(tz=timezone.utc)
        try:
            raw_list, err = await self._get_json("isigmet", params)
            if err == "rate_limited":
                return SigmetResponse(
                    status="rate_limited",
                    retrieved_at=now_utc,
                    message="AviationWeather.gov rate limit reached.",
                )
        except Exception as exc:
            logger.warning("SIGMET retrieval failed: %s", exc)
            return SigmetResponse(
                status="error",
                retrieved_at=now_utc,
                message=f"SIGMET retrieval error: {type(exc).__name__}",
            )

        sigmets: list[SigmetAdvisory] = []
        for item in raw_list or []:
            sigmets.append(
                SigmetAdvisory(
                    advisory_id=(
                        str(item.get("isigmetId"))
                        if item.get("isigmetId") is not None
                        else None
                    ),
                    hazard=item.get("hazard"),
                    raw_sigmet=item.get("rawSigmet"),
                    valid_from=_parse_dt(item.get("validTimeFrom")),
                    valid_to=_parse_dt(item.get("validTimeTo")),
                    fir_id=item.get("firId"),
                    altitude_low=item.get("base"),
                    altitude_high=item.get("top"),
                    source="aviationweather.gov",
                )
            )

        result = SigmetResponse(
            sigmets=sigmets,
            count=len(sigmets),
            status="ok" if sigmets else "empty",
            retrieved_at=now_utc,
        )
        self._cache.set(cache_key, result)
        return result
