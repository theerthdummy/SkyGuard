"""AviationWeather.gov REST Data API provider implementation."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.weather.models import (
    WeatherAdvisory,
    WeatherForecast,
    WeatherObservation,
    WeatherThresholds,
)
from app.weather.normalizer import (
    normalize_advisory,
    normalize_metar,
    normalize_taf,
)
from app.weather.providers.base import WeatherProvider

logger = logging.getLogger(__name__)


class AviationWeatherProvider(WeatherProvider):
    """Async client for https://aviationweather.gov/api/data/ with retry & 429 handling."""

    name = "aviationweather.gov"

    def __init__(
        self,
        base_url: str = "https://aviationweather.gov/api/data",
        timeout_seconds: float = 10.0,
        max_retries: int = 1,
        transport: httpx.AsyncBaseTransport | None = None,
        thresholds: WeatherThresholds | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._transport = transport
        self.thresholds = thresholds or WeatherThresholds()

    async def _get_json(
        self, endpoint: str, params: dict[str, Any]
    ) -> tuple[list[dict[str, Any]] | None, str | None]:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        last_err: str | None = None
        for attempt in range(self.max_retries + 1):
            try:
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
                if not isinstance(data, list):
                    return None, "invalid_response"
                return data, None
            except httpx.TimeoutException:
                last_err = "timeout"
            except httpx.HTTPStatusError as exc:
                last_err = f"http_{exc.response.status_code}"
                if 400 <= exc.response.status_code < 500:
                    return None, last_err
            except Exception as exc:
                logger.warning("AviationWeather %s error: %s", endpoint, exc)
                last_err = "unavailable"
            if attempt < self.max_retries:
                await asyncio.sleep(0.25)
        return None, last_err or "unavailable"

    async def fetch_metar(
        self, station_ids: list[str]
    ) -> tuple[list[WeatherObservation], str | None]:
        ids_clean = [s.strip().upper() for s in station_ids if s.strip()]
        if not ids_clean:
            return [], None
        raw, err = await self._get_json(
            "metar", {"ids": ",".join(ids_clean), "format": "json"}
        )
        if err is not None:
            return [], err
        now = datetime.now(tz=timezone.utc)
        out: list[WeatherObservation] = []
        for item in raw or []:
            obs = normalize_metar(item, retrieved_at=now, thresholds=self.thresholds)
            if obs is not None:
                out.append(obs)
        return out, None

    async def fetch_taf(
        self, station_ids: list[str]
    ) -> tuple[list[WeatherForecast], str | None]:
        ids_clean = [s.strip().upper() for s in station_ids if s.strip()]
        if not ids_clean:
            return [], None
        raw, err = await self._get_json(
            "taf", {"ids": ",".join(ids_clean), "format": "json"}
        )
        if err is not None:
            return [], err
        now = datetime.now(tz=timezone.utc)
        out: list[WeatherForecast] = []
        for item in raw or []:
            fc = normalize_taf(item, retrieved_at=now)
            if fc is not None:
                out.append(fc)
        return out, None

    async def fetch_advisories(
        self, *, hazard: str | None = None
    ) -> tuple[list[WeatherAdvisory], str | None]:
        params: dict[str, Any] = {"format": "json"}
        if hazard:
            params["hazard"] = hazard
        now = datetime.now(tz=timezone.utc)
        advisories: list[WeatherAdvisory] = []
        errors: list[str] = []

        # International SIGMETs
        raw_isig, err_isig = await self._get_json("isigmet", params)
        if err_isig is not None:
            errors.append(f"isigmet:{err_isig}")
        else:
            for item in raw_isig or []:
                adv = normalize_advisory(item, advisory_type="ISIGMET", retrieved_at=now)
                if adv is not None:
                    advisories.append(adv)

        # CONUS/Domestic AIRMETs & SIGMETs
        raw_air, err_air = await self._get_json("airsigmet", params)
        if err_air is not None:
            errors.append(f"airsigmet:{err_air}")
        else:
            for item in raw_air or []:
                adv_type = str(item.get("airSigmetType") or "AIRMET").upper()
                adv = normalize_advisory(item, advisory_type=adv_type, retrieved_at=now)
                if adv is not None:
                    advisories.append(adv)

        if not advisories and len(errors) == 2:
            return [], errors[0].split(":", 1)[1]
        return advisories, None
