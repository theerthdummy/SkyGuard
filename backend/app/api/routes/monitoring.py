"""Phase 6 FastAPI routes for Flight Monitoring & Operational Event Timeline."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.decision_support import service as decision_service
from app.api.routes.dispatch import dispatch_repo
from app.api.routes.safety import safety_engine
from app.api.routes.simulations import manager as sim_manager
from app.api.routes.traffic import traffic_service
from app.database.monitoring_repository import MonitoringRepository
from app.models.dispatch import DecisionStatus
from app.models.monitoring import (
    AircraftTimelineResponse,
    EventCategory,
    EventDataOrigin,
    MonitoringEvent,
    MonitoringEventListResponse,
    MonitoringSummaryResponse,
)

router = APIRouter(tags=["monitoring"])
monitoring_repo = MonitoringRepository()

_SIM_EVENT_MAP: dict[str, EventCategory] = {
    "SIMULATION_STARTED": EventCategory.SIMULATION_STARTED,
    "SIMULATION_PAUSED": EventCategory.SIMULATION_PAUSED,
    "SIMULATION_RESUMED": EventCategory.SIMULATION_RESUMED,
    "SIMULATION_STOPPED": EventCategory.SIMULATION_STOPPED,
    "SIMULATION_RESET": EventCategory.SYSTEM_WARNING,
    "PHASE_CHANGED": EventCategory.FLIGHT_PHASE_CHANGE,
    "WAYPOINT_REACHED": EventCategory.WAYPOINT_REACHED,
    "DESTINATION_REACHED": EventCategory.AIRCRAFT_ARRIVAL,
    "LOW_FUEL": EventCategory.FUEL_WARNING,
    "FUEL_EXHAUSTED": EventCategory.FUEL_WARNING,
}


def sync_monitoring_events() -> None:
    """Pull significant events idempotently from source-of-truth modules."""
    batch: list[MonitoringEvent] = []

    # 1. Simulation events
    for sim_state in sim_manager.list_all().items:
        inst = sim_manager.get(sim_state.simulation_id)
        if not inst:
            continue
        for ev in inst.events:
            cat = _SIM_EVENT_MAP.get(ev.event_type, EventCategory.SYSTEM_WARNING)
            batch.append(
                MonitoringEvent(
                    event_id=f"sim-{ev.event_id}",
                    event_type=cat,
                    severity=ev.severity.value,
                    source_module="simulation_engine",
                    aircraft_id=ev.aircraft_id,
                    simulation_id=ev.simulation_id,
                    title=ev.event_type.replace("_", " "),
                    description=ev.message,
                    event_timestamp=ev.timestamp,
                    metadata=ev.metadata,
                    data_origin=EventDataOrigin.SIMULATED,
                )
            )

    # 2. Safety engine events
    for sev in safety_engine.list_events():
        cat = (
            EventCategory.FUEL_WARNING
            if "FUEL" in sev.event_type
            else EventCategory.TRAFFIC_WARNING
            if "CONFLICT" in sev.event_type
            else EventCategory.SAFETY_ASSESSMENT
        )
        origin = (
            EventDataOrigin.REAL if sev.source == "REAL" else EventDataOrigin.SIMULATED
        )
        batch.append(
            MonitoringEvent(
                event_id=f"saf-{sev.event_id}",
                event_type=cat,
                severity=sev.severity.value,
                source_module="safety_engine",
                aircraft_id=sev.aircraft_id,
                simulation_id=sev.simulation_id,
                title=sev.event_type.replace("_", " "),
                description=sev.description,
                event_timestamp=sev.timestamp,
                metadata={"status": sev.status.value},
                data_origin=origin,
            )
        )

    # 3. AI Recommendations
    for rec in decision_service.list_recommendations():
        batch.append(
            MonitoringEvent(
                event_id=f"ai-{rec.recommendation_id}",
                event_type=EventCategory.AI_RECOMMENDATION,
                severity=rec.severity.value,
                source_module="decision_support",
                aircraft_id=rec.aircraft_id,
                simulation_id=rec.simulation_id,
                recommendation_id=rec.recommendation_id,
                title=rec.title,
                description=rec.summary,
                event_timestamp=rec.created_at,
                metadata={"category": rec.category.value, "status": rec.status.value},
                data_origin=EventDataOrigin.SIMULATED,
            )
        )

    # 4. Dispatcher decisions
    for dec in dispatch_repo.list_decisions(page=1, page_size=100).items:
        batch.append(
            MonitoringEvent(
                event_id=f"dsp-{dec.decision_id}-{dec.decision_status.value}",
                event_type=EventCategory.DISPATCH_DECISION,
                severity=dec.recommendation_severity or "INFO",
                source_module="dispatch_workflow",
                aircraft_id=dec.aircraft_id,
                simulation_id=dec.simulation_id,
                recommendation_id=dec.recommendation_id,
                decision_id=dec.decision_id,
                title=f"Dispatch: {dec.decision_status.value}",
                description=dec.decision_reason
                or dec.recommendation_title
                or dec.recommendation_id,
                event_timestamp=dec.updated_at,
                metadata={"dispatcher_id": dec.dispatcher_id},
                data_origin=EventDataOrigin.SYSTEM,
            )
        )

    if batch:
        monitoring_repo.record_many(batch)


@router.get("/summary", response_model=MonitoringSummaryResponse)
def get_monitoring_summary() -> MonitoringSummaryResponse:
    sync_monitoring_events()
    t_status = traffic_service.get_status()
    sims = sim_manager.list_all().items
    active_sim_ac = sum(
        len(s.aircraft) for s in sims if s.status.value == "RUNNING"
    )
    open_safety = [
        e for e in safety_engine.list_events() if e.status.value != "RESOLVED"
    ]
    open_recs = [
        r
        for r in decision_service.list_recommendations()
        if r.status.value == "OPEN"
    ]
    disp_summary = dispatch_repo.summary()
    recent = monitoring_repo.list_events(page=1, page_size=8, order="desc").items

    return MonitoringSummaryResponse(
        active_real_aircraft=t_status.cached_aircraft_count,
        active_simulated_aircraft=active_sim_ac,
        active_safety_events=len(open_safety),
        pending_recommendations=len(open_recs),
        pending_dispatcher_decisions=disp_summary.pending_count,
        total_recorded_events=monitoring_repo.count_all(),
        recent_events=recent,
    )


@router.get("/events", response_model=MonitoringEventListResponse)
def list_monitoring_events(
    aircraft_id: str | None = Query(default=None),
    simulation_id: str | None = Query(default=None),
    event_type: EventCategory | None = Query(default=None),
    severity: str | None = Query(default=None),
    source_module: str | None = Query(default=None),
    data_origin: EventDataOrigin | None = Query(default=None),
    from_ts: str | None = Query(default=None),
    to_ts: str | None = Query(default=None),
    order: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> MonitoringEventListResponse:
    sync_monitoring_events()
    return monitoring_repo.list_events(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        event_type=event_type,
        severity=severity,
        source_module=source_module,
        data_origin=data_origin,
        from_ts=from_ts,
        to_ts=to_ts,
        order=order,
        page=page,
        page_size=page_size,
    )


@router.get("/active-events", response_model=MonitoringEventListResponse)
def get_active_events() -> MonitoringEventListResponse:
    sync_monitoring_events()
    return monitoring_repo.list_events(order="desc", page=1, page_size=25)


@router.get("/events/{event_id}", response_model=MonitoringEvent)
def get_monitoring_event(event_id: str) -> MonitoringEvent:
    sync_monitoring_events()
    ev = monitoring_repo.get_event(event_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Monitoring event '{event_id}' not found.",
        )
    return ev


@router.get(
    "/aircraft/{aircraft_id}/timeline",
    response_model=AircraftTimelineResponse,
)
def get_aircraft_timeline(aircraft_id: str) -> AircraftTimelineResponse:
    sync_monitoring_events()
    res = monitoring_repo.list_events(
        aircraft_id=aircraft_id, order="asc", page=1, page_size=200
    )
    return AircraftTimelineResponse(
        aircraft_id=aircraft_id,
        events=res.items,
        total=res.total,
    )
