"""Phase 2 FastAPI routes for live OpenSky Network aircraft traffic."""

from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query, status

from app.aviation.cache import TTLCache
from app.core.config import settings
from app.models.traffic import (
    LiveTrafficAircraft,
    LiveTrafficResponse,
    TrafficProviderStatus,
)

router = APIRouter(tags=["traffic"])

M_TO_FT = 3.28084
MPS_TO_KTS = 1.943844
MPS_TO_FPM = 196.8504
STALE_THRESHOLD_SECONDS = 120.0


class LiveTrafficService:
    """Dedicated OpenSky state-vector collector with OAuth2, caching & dedup."""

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
        self.client_id = (client_id if client_id is not None else settings.opensky_client_id).strip()
        self.client_secret = (
            client_secret if client_secret is not None else settings.opensky_client_secret
        ).strip()
        self.api_base_url = api_base_url.rstrip("/")
        self.token_url = token_url
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self._cache = TTLCache(default_ttl=cache_ttl_seconds)
        self._by_icao24: dict[str, LiveTrafficAircraft] = {}
        self._last_success: datetime | None = None
        self._token: str | None = None
        self._token_exp: float = 0.0
        self.on_traffic_batch = None

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def get_status(self) -> TrafficProviderStatus:
        return TrafficProviderStatus(
            configured=self.is_configured,
            status="configured" if self.is_configured else "unconfigured",
            cache_ttl_seconds=self.cache_ttl_seconds,
            cache_entries=self._cache.size(),
            last_successful_fetch=self._last_success,
            cached_aircraft_count=len(self._by_icao24),
        )

    @staticmethod
    def normalize_state_vector(
        raw: list[Any], now_epoch: float | None = None
    ) -> LiveTrafficAircraft | None:
        if not raw or len(raw) < 12 or not raw[0]:
            return None

        icao24 = str(raw[0]).strip().lower()
        lon = float(raw[5]) if raw[5] is not None else None
        lat = float(raw[6]) if raw[6] is not None else None
        if lon is not None and not (-180.0 <= lon <= 180.0):
            lon = None
        if lat is not None and not (-90.0 <= lat <= 90.0):
            lat = None

        baro_m = float(raw[7]) if raw[7] is not None else None
        geo_m = float(raw[13]) if len(raw) > 13 and raw[13] is not None else None
        vel_mps = float(raw[9]) if raw[9] is not None else None
        vrate_mps = float(raw[11]) if raw[11] is not None else None

        callsign = str(raw[1]).strip() if raw[1] else None
        if callsign == "":
            callsign = None

        origin_country = str(raw[2]).strip() if raw[2] else None
        time_pos = int(raw[3]) if raw[3] is not None else None
        last_contact = int(raw[4]) if raw[4] is not None else None

        ref_now = now_epoch if now_epoch is not None else datetime.now(tz=timezone.utc).timestamp()
        freshness = round(max(0.0, ref_now - last_contact), 1) if last_contact is not None else None
        last_dt = (
            datetime.fromtimestamp(float(last_contact), tz=timezone.utc)
            if last_contact is not None
            else None
        )

        return LiveTrafficAircraft(
            icao24=icao24,
            callsign=callsign,
            origin_country=origin_country,
            time_position=time_pos,
            last_contact=last_contact,
            longitude=lon,
            latitude=lat,
            baro_altitude_ft=round(baro_m * M_TO_FT, 1) if baro_m is not None else None,
            geo_altitude_ft=round(geo_m * M_TO_FT, 1) if geo_m is not None else None,
            on_ground=bool(raw[8]) if raw[8] is not None else None,
            velocity_kts=round(vel_mps * MPS_TO_KTS, 1) if vel_mps is not None else None,
            true_track_deg=round(float(raw[10]), 1) if raw[10] is not None else None,
            vertical_rate_fpm=round(vrate_mps * MPS_TO_FPM, 0) if vrate_mps is not None else None,
            squawk=str(raw[14]).strip() if len(raw) > 14 and raw[14] else None,
            spi=bool(raw[15]) if len(raw) > 15 and raw[15] is not None else None,
            position_source=int(raw[16]) if len(raw) > 16 and raw[16] is not None else None,
            source="REAL",
            provider="opensky",
            last_updated=last_dt,
            freshness_seconds=freshness,
            stale=(freshness is not None and freshness > STALE_THRESHOLD_SECONDS),
        )

    async def _fetch_token(self, client: httpx.AsyncClient, force: bool = False) -> str:
        import time

        now = time.monotonic()
        if not force and self._token and now < self._token_exp - 30:
            return self._token

        resp = await client.post(
            self.token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        resp.raise_for_status()
        data = resp.json()
        tok = data.get("access_token")
        if not tok:
            raise ValueError("Missing access_token in OpenSky token response.")
        self._token = tok
        self._token_exp = time.monotonic() + max(float(data.get("expires_in", 300)), 60.0)
        return tok

    async def fetch(
        self,
        lamin: float | None = None,
        lomin: float | None = None,
        lamax: float | None = None,
        lomax: float | None = None,
    ) -> LiveTrafficResponse:
        bbox: dict[str, float] = {}
        if all(v is not None for v in (lamin, lomin, lamax, lomax)):
            bbox = {
                "lamin": float(lamin),
                "lomin": float(lomin),
                "lamax": float(lamax),
                "lomax": float(lomax),
            }

        cache_key = f"tr:{bbox.get('lamin')}:{bbox.get('lomin')}:{bbox.get('lamax')}:{bbox.get('lomax')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached.model_copy(update={"cached": True, "status": "cached"})

        now_utc = datetime.now(tz=timezone.utc)
        if not self.is_configured:
            return LiveTrafficResponse(
                items=[],
                count=0,
                status="unconfigured",
                retrieved_at=now_utc,
                bbox=bbox or None,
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
                resp = await client.get(
                    f"{self.api_base_url}/states/all",
                    params=bbox or None,
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code == 401:
                    token = await self._fetch_token(client, force=True)
                    resp = await client.get(
                        f"{self.api_base_url}/states/all",
                        params=bbox or None,
                        headers={"Authorization": f"Bearer {token}"},
                    )
                if resp.status_code == 429:
                    return LiveTrafficResponse(
                        status="rate_limited",
                        retrieved_at=now_utc,
                        bbox=bbox or None,
                        message="OpenSky API rate limit reached.",
                    )
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:
            return LiveTrafficResponse(
                status="error",
                retrieved_at=now_utc,
                bbox=bbox or None,
                message=f"OpenSky error: {type(exc).__name__}",
            )

        # Deduplicate by icao24 keeping the newest last_contact observation
        dedup: dict[str, LiveTrafficAircraft] = {}
        now_epoch = now_utc.timestamp()
        for row in payload.get("states") or []:
            ac = self.normalize_state_vector(row, now_epoch=now_epoch)
            if ac is None:
                continue
            prev = dedup.get(ac.icao24)
            if prev is None or (ac.last_contact or 0) >= (prev.last_contact or 0):
                dedup[ac.icao24] = ac

        for k, v in dedup.items():
            self._by_icao24[k] = v

        self._last_success = now_utc
        if self.on_traffic_batch and dedup:
            try:
                self.on_traffic_batch(list(dedup.values()))
            except Exception:
                pass
        result = LiveTrafficResponse(
            items=list(dedup.values()),
            count=len(dedup),
            status="ok",
            cached=False,
            retrieved_at=now_utc,
            bbox=bbox or None,
        )
        self._cache.set(cache_key, result)
        return result

    def get_aircraft(self, icao24: str) -> LiveTrafficAircraft | None:
        return self._by_icao24.get(icao24.strip().lower())


traffic_service = LiveTrafficService()


@router.get("/status", response_model=TrafficProviderStatus)
def traffic_status() -> TrafficProviderStatus:
    return traffic_service.get_status()


@router.get("/live", response_model=LiveTrafficResponse)
async def get_live_traffic() -> LiveTrafficResponse:
    return await traffic_service.fetch()


@router.get("/viewport", response_model=LiveTrafficResponse)
async def get_viewport_traffic(
    lamin: float = Query(..., ge=-90, le=90),
    lomin: float = Query(..., ge=-180, le=180),
    lamax: float = Query(..., ge=-90, le=90),
    lomax: float = Query(..., ge=-180, le=180),
) -> LiveTrafficResponse:
    return await traffic_service.fetch(lamin=lamin, lomin=lomin, lamax=lamax, lomax=lomax)


@router.get("/aircraft/{icao24}", response_model=LiveTrafficAircraft)
def get_live_aircraft(icao24: str) -> LiveTrafficAircraft:
    ac = traffic_service.get_aircraft(icao24)
    if ac is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Real aircraft '{icao24.lower()}' not found in live cache.",
        )
    return ac
