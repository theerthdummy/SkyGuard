"""OpenSky Network REST API client with OAuth2 client-credentials auth."""

import logging
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.aviation.cache import TTLCache
from app.aviation.schemas import AircraftState, ProviderStatus, TrafficResponse

logger = logging.getLogger(__name__)

MPS_TO_KNOTS = 1.943844


class OpenSkyClient:
    """Async client for OpenSky Network live state vectors.

    Credentials are kept strictly server-side in backend environment variables.
    """

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        api_base_url: str = "https://opensky-network.org/api",
        token_url: str = (
            "https://auth.opensky-network.org/auth/realms/"
            "opensky-network/protocol/openid-connect/token"
        ),
        cache_ttl_seconds: int = 15,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.client_id = (client_id or "").strip()
        self.client_secret = (client_secret or "").strip()
        self.api_base_url = api_base_url.rstrip("/")
        self.token_url = token_url
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._transport = transport

        self._cache = TTLCache(default_ttl=cache_ttl_seconds)
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            name="opensky",
            configured=self.is_configured,
            status="configured" if self.is_configured else "unconfigured",
            cache_ttl_seconds=self.cache_ttl_seconds,
            details={
                "auth_mode": "oauth2_client_credentials" if self.is_configured else "none",
                "endpoint": f"{self.api_base_url}/states/all",
                "cache_entries": self._cache.size(),
            },
        )

    async def _fetch_token(self, client: httpx.AsyncClient, force: bool = False) -> str:
        now = time.monotonic()
        if not force and self._access_token and now < self._token_expires_at - 30:
            return self._access_token

        response = await client.post(
            self.token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        payload = response.json()
        token = payload.get("access_token")
        if not token:
            raise ValueError("OpenSky token response missing access_token")

        expires_in = float(payload.get("expires_in", 300))
        self._access_token = token
        self._token_expires_at = time.monotonic() + max(expires_in, 60.0)
        return token

    @staticmethod
    def _normalize_state(raw: list[Any]) -> AircraftState | None:
        """Convert an OpenSky state vector array into an AircraftState."""
        if not raw or len(raw) < 12 or not raw[0]:
            return None

        icao24 = str(raw[0]).strip().lower()
        callsign = str(raw[1]).strip() if raw[1] else None
        if callsign == "":
            callsign = None

        lon = float(raw[5]) if raw[5] is not None else None
        lat = float(raw[6]) if raw[6] is not None else None
        baro_alt = float(raw[7]) if raw[7] is not None else None
        geo_alt = float(raw[13]) if len(raw) > 13 and raw[13] is not None else None
        altitude = geo_alt if geo_alt is not None else baro_alt

        velocity_mps = float(raw[9]) if raw[9] is not None else None
        ground_speed = (
            round(velocity_mps * MPS_TO_KNOTS, 1) if velocity_mps is not None else None
        )
        heading = float(raw[10]) if raw[10] is not None else None
        vertical_rate = float(raw[11]) if raw[11] is not None else None
        on_ground = bool(raw[8]) if raw[8] is not None else None

        ts_raw = raw[4] if len(raw) > 4 and raw[4] is not None else raw[3]
        last_updated = (
            datetime.fromtimestamp(float(ts_raw), tz=timezone.utc)
            if ts_raw is not None
            else None
        )

        return AircraftState(
            icao24=icao24,
            callsign=callsign,
            latitude=lat,
            longitude=lon,
            altitude=altitude,
            ground_speed=ground_speed,
            heading=heading,
            vertical_rate=vertical_rate,
            on_ground=on_ground,
            source="opensky",
            last_updated=last_updated,
        )

    async def get_traffic(
        self,
        lamin: float | None = None,
        lomin: float | None = None,
        lamax: float | None = None,
        lomax: float | None = None,
    ) -> TrafficResponse:
        bbox_params: dict[str, float] = {}
        if all(v is not None for v in (lamin, lomin, lamax, lomax)):
            bbox_params = {
                "lamin": float(lamin),
                "lomin": float(lomin),
                "lamax": float(lamax),
                "lomax": float(lomax),
            }

        cache_key = (
            f"traffic:{bbox_params.get('lamin')}:{bbox_params.get('lomin')}:"
            f"{bbox_params.get('lamax')}:{bbox_params.get('lomax')}"
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached.model_copy(update={"cached": True, "status": "cached"})

        now_utc = datetime.now(tz=timezone.utc)
        if not self.is_configured:
            return TrafficResponse(
                aircraft=[],
                count=0,
                source="opensky",
                status="unconfigured",
                cached=False,
                retrieved_at=now_utc,
                bbox=bbox_params or None,
                message=(
                    "OpenSky OAuth2 credentials are not configured "
                    "(set OPENSKY_CLIENT_ID and OPENSKY_CLIENT_SECRET in backend/.env)."
                ),
            )

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, transport=self._transport
            ) as client:
                token = await self._fetch_token(client)
                headers = {"Authorization": f"Bearer {token}"}
                resp = await client.get(
                    f"{self.api_base_url}/states/all",
                    params=bbox_params or None,
                    headers=headers,
                )

                # Retry once on expired/rejected token
                if resp.status_code == 401:
                    logger.info("OpenSky token expired/rejected; refreshing token.")
                    token = await self._fetch_token(client, force=True)
                    headers = {"Authorization": f"Bearer {token}"}
                    resp = await client.get(
                        f"{self.api_base_url}/states/all",
                        params=bbox_params or None,
                        headers=headers,
                    )

                if resp.status_code == 429:
                    return TrafficResponse(
                        aircraft=[],
                        count=0,
                        source="opensky",
                        status="rate_limited",
                        cached=False,
                        retrieved_at=now_utc,
                        bbox=bbox_params or None,
                        message="OpenSky API rate limit reached. Try again shortly.",
                    )

                resp.raise_for_status()
                payload = resp.json()
        except httpx.TimeoutException:
            logger.warning("OpenSky request timed out.")
            return TrafficResponse(
                aircraft=[],
                count=0,
                source="opensky",
                status="error",
                retrieved_at=now_utc,
                bbox=bbox_params or None,
                message="OpenSky API request timed out.",
            )
        except Exception as exc:
            logger.warning("OpenSky API error: %s", exc)
            return TrafficResponse(
                aircraft=[],
                count=0,
                source="opensky",
                status="error",
                retrieved_at=now_utc,
                bbox=bbox_params or None,
                message=f"OpenSky API error: {type(exc).__name__}",
            )

        raw_states = payload.get("states") or []
        aircraft: list[AircraftState] = []
        for row in raw_states:
            normalized = self._normalize_state(row)
            if normalized is not None:
                aircraft.append(normalized)

        result = TrafficResponse(
            aircraft=aircraft,
            count=len(aircraft),
            source="opensky",
            status="ok",
            cached=False,
            retrieved_at=now_utc,
            bbox=bbox_params or None,
        )
        self._cache.set(cache_key, result)
        return result
