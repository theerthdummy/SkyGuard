"""Abstract base class for weather data providers."""

from abc import ABC, abstractmethod

from app.weather.models import WeatherAdvisory, WeatherForecast, WeatherObservation


class WeatherProvider(ABC):
    name: str = "unknown"

    @abstractmethod
    async def fetch_metar(
        self, station_ids: list[str]
    ) -> tuple[list[WeatherObservation], str | None]:
        """Return (observations, error_status)."""

    @abstractmethod
    async def fetch_taf(
        self, station_ids: list[str]
    ) -> tuple[list[WeatherForecast], str | None]:
        """Return (forecasts, error_status)."""

    @abstractmethod
    async def fetch_advisories(
        self, *, hazard: str | None = None
    ) -> tuple[list[WeatherAdvisory], str | None]:
        """Return (advisories, error_status)."""
