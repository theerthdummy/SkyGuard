"""FastAPI application entrypoint for SkyGuard."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agentic.audit_repository import AgenticAuditRepository
from app.agentic.checkpointer import PostgresCheckpointerProvider
from app.agentic.nodes import SupervisorNodes
from app.agentic.postgres_pool import PostgresPoolManager
from app.agentic.service import AgenticSupervisorService

from app.api.routes.agentic import router as agentic_router
from app.api.routes.aircraft import router as aircraft_router
from app.api.routes.airports import router as airports_router
from app.api.routes.aviation import router as aviation_router
from app.api.routes.conditions import router as conditions_router
from app.api.routes.decision_support import router as decision_support_router
from app.api.routes.dispatch import router as dispatch_router
from app.api.routes.diversion import diversion_service
from app.api.routes.diversion import router as diversion_router
from app.api.routes.fleet import router as fleet_router
from app.api.routes.flight_plans import router as flight_plans_router
from app.api.routes.health import router as health_router
from app.api.routes.historical import router as historical_router
from app.api.routes.monitoring import router as monitoring_router
from app.api.routes.navigation import router as navigation_router
from app.api.routes.performance import router as performance_router
from app.api.routes.recovery import router as recovery_router
from app.api.routes.replay import router as replay_router
from app.api.routes.replay import track_recorder
from app.api.routes.safety import router as safety_router
from app.api.routes.safety import safety_engine
from app.api.routes.simulations import manager as sim_manager
from app.api.routes.simulations import router as simulations_router
from app.api.routes.traffic import router as traffic_router
from app.api.routes.traffic import traffic_service
from app.api.routes.weather import router as weather_router
from app.api.websocket.simulation_ws import router as simulation_ws_router
from app.core.config import settings
from app.diversion.models import AircraftStateSnapshot

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        import asyncio

        main_loop = asyncio.get_running_loop()
        provider: PostgresCheckpointerProvider | None = None
        if settings.langgraph_checkpoint_enabled:
            pool_mgr = PostgresPoolManager(
                settings.build_postgres_conninfo(),
                min_size=settings.langgraph_postgres_pool_min,
                max_size=settings.langgraph_postgres_pool_max,
                timeout=settings.langgraph_postgres_connect_timeout,
            )
            provider = PostgresCheckpointerProvider(pool_mgr)
            try:
                await provider.initialize()
                app_instance.state.checkpoint_provider = provider
                def _current_run_id(aid: str) -> str | None:
                    for sim_snap in sim_manager.list_all().items:
                        if any(ac.aircraft_id == aid for ac in sim_snap.aircraft):
                            inst = sim_manager.get(sim_snap.simulation_id)
                            return inst.run_id if inst is not None else sim_snap.run_id
                    return None

                app_instance.state.agentic_service = AgenticSupervisorService(
                    nodes=SupervisorNodes(),
                    checkpointer_provider=provider,
                    audit_repo=AgenticAuditRepository(),
                    current_run_id_provider=_current_run_id,
                )
                app_instance.state.agentic_loop = main_loop
            except Exception as exc:
                app_instance.state.checkpoint_provider = provider
                app_instance.state.agentic_service = None
                app_instance.state.agentic_loop = None
                if settings.langgraph_checkpoint_required:
                    logger.error(
                        "Required PostgreSQL checkpointing failed to initialize: %s",
                        type(exc).__name__,
                    )
                    raise
                logger.warning(
                    "PostgreSQL checkpointing enabled but unavailable (%s); durable checkpoints offline.",
                    type(exc).__name__,
                )
        else:
            app_instance.state.checkpoint_provider = None
            app_instance.state.agentic_service = None
            app_instance.state.agentic_loop = None

        try:
            yield
        finally:
            if provider is not None:
                await provider.close()

    application = FastAPI(
        title=settings.app_title,
        description=settings.app_description,
        version=settings.app_version,
        docs_url=settings.docs_url,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error while processing %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    application.include_router(health_router, prefix="/api")
    application.include_router(agentic_router, prefix="/api/agentic")
    application.include_router(historical_router, prefix="/api/historical")
    application.include_router(aviation_router, prefix="/api/aviation")
    application.include_router(conditions_router, prefix="/api/conditions")
    application.include_router(airports_router, prefix="/api/airports")
    application.include_router(aircraft_router, prefix="/api/aircraft")
    application.include_router(navigation_router, prefix="/api/navigation")
    application.include_router(performance_router, prefix="/api/performance")
    application.include_router(recovery_router, prefix="/api/recovery")
    application.include_router(safety_router, prefix="/api/safety")
    application.include_router(simulations_router, prefix="/api/simulations")
    application.include_router(decision_support_router, prefix="/api/decision-support")
    application.include_router(dispatch_router, prefix="/api/dispatch")
    application.include_router(diversion_router, prefix="/api/diversion")
    application.include_router(fleet_router, prefix="/api/fleet")
    application.include_router(flight_plans_router, prefix="/api/flight-plans")
    application.include_router(monitoring_router, prefix="/api/monitoring")
    application.include_router(replay_router, prefix="/api/replay")
    application.include_router(traffic_router, prefix="/api/traffic")
    application.include_router(weather_router, prefix="/api/weather")
    application.include_router(simulation_ws_router)

    # Wire non-blocking Phase 7 historical track recording without circular imports
    sim_manager.set_track_callback(
        lambda sim_id, ac_list, force=False: track_recorder.record_simulated(
            sim_id, ac_list, force=force
        )
    )
    traffic_service.on_traffic_batch = (
        lambda ac_list: track_recorder.record_real_batch(ac_list)
    )

    # Wire Phase 9 strictly event-triggered Diversion Engine to Safety Engine
    def _snapshot_provider(aircraft_id: str, simulation_id: str | None):
        if simulation_id:
            inst = sim_manager.get(simulation_id)
            if inst and aircraft_id in inst.aircraft:
                ac = inst.aircraft[aircraft_id]
                return AircraftStateSnapshot(
                    aircraft_id=ac.aircraft_id,
                    simulation_id=simulation_id,
                    data_origin=ac.source,
                    latitude=ac.latitude,
                    longitude=ac.longitude,
                    altitude_ft=ac.altitude_ft,
                    groundspeed_kts=ac.groundspeed_kts,
                    heading_deg=ac.heading_deg,
                    origin_icao=ac.origin_icao,
                    destination_icao=ac.destination_icao,
                    flight_phase=ac.flight_phase.value,
                    fuel_capacity_kg=ac.fuel_capacity_kg,
                    fuel_remaining_kg=ac.fuel_remaining_kg,
                    fuel_flow_kg_per_hour=ac.fuel_flow_kg_per_hour,
                )
        return None

    diversion_service.state_provider = _snapshot_provider

    def _on_safety_event(event):
        import asyncio
        from app.diversion.trigger import should_trigger_diversion

        # Keep existing Phase 9 Diversion Engine fully intact
        diversion_service.handle_safety_event(event)

        # Non-blocking dispatch to durable LangGraph supervisor when enabled
        svc = getattr(application.state, "agentic_service", None)
        loop = getattr(application.state, "agentic_loop", None)
        if svc is None or loop is None or loop.is_closed():
            return
        eligible, _ = should_trigger_diversion(event, diversion_service.policy)
        if not eligible:
            return
        snap = _snapshot_provider(event.aircraft_id, event.simulation_id)
        inst = sim_manager.get(event.simulation_id) if event.simulation_id else None
        payload = {
            "source_event_id": event.event_id,
            "simulation_run_id": inst.run_id if inst is not None else None,
            "expected_run_id": inst.run_id if inst is not None else None,
            "aircraft_id": event.aircraft_id,
            "callsign": event.aircraft_id,
            "event_category": event.event_type,
            "event_severity": event.severity.value if hasattr(event.severity, "value") else str(event.severity),
            "event_status": event.status.value if hasattr(event.status, "value") else str(event.status),
            "data_origin": event.source or "SIMULATED",
            "origin": snap.origin_icao if snap else None,
            "destination": snap.destination_icao if snap else None,
            "aircraft_telemetry": (
                {
                    "simulation_id": event.simulation_id,
                    "latitude": snap.latitude,
                    "longitude": snap.longitude,
                    "altitude_ft": snap.altitude_ft,
                    "groundspeed_kts": snap.groundspeed_kts,
                    "heading_deg": snap.heading_deg,
                    "flight_phase": snap.flight_phase,
                }
                if snap
                else {"simulation_id": event.simulation_id}
            ),
            "fuel_state": (
                {
                    "fuel_capacity_kg": snap.fuel_capacity_kg,
                    "fuel_remaining_kg": snap.fuel_remaining_kg,
                    "fuel_flow_kg_per_hour": snap.fuel_flow_kg_per_hour,
                }
                if snap
                else {}
            ),
        }
        try:
            loop.call_soon_threadsafe(asyncio.create_task, svc.process_event(payload))
        except Exception:
            logger.exception("Failed to schedule LangGraph workflow for %s", event.event_id)

    safety_engine.on_event_created = _on_safety_event
    return application


app = create_app()
