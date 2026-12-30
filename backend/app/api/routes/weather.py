"""Phase 8 FastAPI routes for Weather Intelligence & Dynamic Route Risk Analysis."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.safety import safety_engine
from app.weather.models import (
    AirportWeatherSummary,
    RouteWeatherAssessmentRequest,
    RouteWeatherAssessmentResponse,
    WeatherAdvisory,
    WeatherForecast,
    WeatherObservation,
    WeatherStatusResponse,
)
from app.weather.layers import (
    fetch_precipitation_layer,
    fetch_station_observations_geojson,
    get_layer_catalogue,
)
from app.weather.service import WeatherIntelligenceService

router = APIRouter(tags=["weather"])
weather_service = WeatherIntelligenceService()


@router.get("/status", response_model=WeatherStatusResponse)
def get_weather_status() -> WeatherStatusResponse:
    return weather_service.get_status()


@router.get("/metar/{station_id}")
async def get_station_metar(station_id: str) -> dict:
    obs, err, cached = await weather_service.get_metar(station_id)
    if err is not None:
        return {
            "station_id": station_id.upper(),
            "status": err,
            "observation": None,
            "cached": False,
            "message": f"AviationWeather.gov returned '{err}'.",
        }
    if obs is None:
        return {
            "station_id": station_id.upper(),
            "status": "unavailable",
            "observation": None,
            "cached": False,
            "message": f"No METAR reported for '{station_id.upper()}'.",
        }
    return {
        "station_id": obs.station_id,
        "status": "cached" if cached else "ok",
        "observation": obs.model_dump(mode="json"),
        "cached": cached,
    }


@router.get("/taf/{station_id}")
async def get_station_taf(station_id: str) -> dict:
    fc, err, cached = await weather_service.get_taf(station_id)
    if err is not None:
        return {
            "station_id": station_id.upper(),
            "status": err,
            "forecast": None,
            "cached": False,
            "message": f"AviationWeather.gov returned '{err}'.",
        }
    if fc is None:
        return {
            "station_id": station_id.upper(),
            "status": "unavailable",
            "forecast": None,
            "cached": False,
            "message": f"No TAF reported for '{station_id.upper()}'.",
        }
    return {
        "station_id": fc.station_id,
        "status": "cached" if cached else "ok",
        "forecast": fc.model_dump(mode="json"),
        "cached": cached,
    }


@router.get("/advisories")
async def list_weather_advisories(
    hazard: str | None = Query(default=None),
    geojson: bool = Query(default=False),
) -> dict:
    advs, err, cached = await weather_service.get_advisories(hazard=hazard)
    if geojson:
        features = [
            {
                "type": "Feature",
                "geometry": a.geometry,
                "properties": {
                    "advisory_id": a.advisory_id,
                    "advisory_type": a.advisory_type,
                    "hazard_type": a.hazard_type,
                    "issuing_authority": a.issuing_authority,
                    "valid_from": a.valid_from.isoformat() if a.valid_from else None,
                    "valid_to": a.valid_to.isoformat() if a.valid_to else None,
                    "altitude_min": a.altitude_min,
                    "altitude_max": a.altitude_max,
                    "description": (a.description or "")[:240],
                    "source": a.source,
                },
            }
            for a in advs
            if a.geometry is not None
        ]
        return {
            "status": err or ("cached" if cached else "ok"),
            "count": len(features),
            "cached": cached,
            "geojson": {"type": "FeatureCollection", "features": features},
        }
    return {
        "status": err or ("cached" if cached else "ok"),
        "count": len(advs),
        "cached": cached,
        "advisories": [a.model_dump(mode="json") for a in advs],
    }


@router.get("/airport/{airport_ident}", response_model=AirportWeatherSummary)
async def get_airport_weather(airport_ident: str) -> AirportWeatherSummary:
    return await weather_service.get_airport_weather(airport_ident)


@router.post("/route-assessment", response_model=RouteWeatherAssessmentResponse)
async def assess_route_weather(
    req: RouteWeatherAssessmentRequest,
) -> RouteWeatherAssessmentResponse:
    res = await weather_service.assess_route(req)
    # Feed validated findings into the Safety Intelligence Engine (deduplicated)
    if req.aircraft_id and res.findings:
        safety_engine.record_weather_findings(
            aircraft_id=req.aircraft_id,
            simulation_id=req.simulation_id,
            findings=res.findings,
        )
    return res


@router.get("/historical/{station_id}", response_model=WeatherObservation)
def get_historical_station_weather(
    station_id: str,
    at: datetime = Query(..., description="Replay timestamp (ISO-8601 UTC)"),
) -> WeatherObservation:
    obs = weather_service.get_historical_weather(station_id, at)
    if obs is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"No historical weather observation recorded for '{station_id.upper()}' "
                f"at or before {at.isoformat()}."
            ),
        )
    return obs


@router.get("/layers")
def list_weather_layers() -> dict:
    items = get_layer_catalogue()
    return {"layers": items, "total": len(items)}


@router.get("/layers/{layer_id}/status")
def get_weather_layer_status(layer_id: str) -> dict:
    for item in get_layer_catalogue():
        if item["layer_id"] == layer_id.lower():
            return item
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Unknown weather layer '{layer_id}'.",
    )


@router.get("/precipitation")
async def get_precipitation_radar_layer() -> dict:
    return await fetch_precipitation_layer()


@router.get("/wind")
async def get_wind_layer() -> dict:
    raw = await fetch_station_observations_geojson(weather_service)
    feats = [
        f for f in raw["features"] if f["properties"].get("wind_speed_kt") is not None
    ]
    return {
        "layer_id": "wind",
        "status": raw["status"],
        "source": raw["source"],
        "units": "deg / kt",
        "retrieved_at": raw["retrieved_at"],
        "cached": raw["cached"],
        "count": len(feats),
        "geojson": {"type": "FeatureCollection", "features": feats},
    }


@router.get("/clouds")
async def get_clouds_layer() -> dict:
    raw = await fetch_station_observations_geojson(weather_service)
    feats = [
        f for f in raw["features"] if f["properties"].get("cloud_cover") is not None
    ]
    return {
        "layer_id": "clouds",
        "status": raw["status"],
        "source": raw["source"],
        "units": "CLR/FEW/SCT/BKN/OVC",
        "retrieved_at": raw["retrieved_at"],
        "cached": raw["cached"],
        "count": len(feats),
        "geojson": {"type": "FeatureCollection", "features": feats},
    }


@router.get("/temperature")
async def get_temperature_layer() -> dict:
    raw = await fetch_station_observations_geojson(weather_service)
    feats = [
        f for f in raw["features"] if f["properties"].get("temperature_c") is not None
    ]
    return {
        "layer_id": "temperature",
        "status": raw["status"],
        "source": raw["source"],
        "units": "°C",
        "retrieved_at": raw["retrieved_at"],
        "cached": raw["cached"],
        "count": len(feats),
        "geojson": {"type": "FeatureCollection", "features": feats},
    }
