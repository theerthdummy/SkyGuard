"""Phase 7 FastAPI routes for Historical Flight Replay & Event Reconstruction."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.monitoring import monitoring_repo, sync_monitoring_events
from app.database.track_repository import TrackRepository
from app.models.replay import (
    LoadReplayRequest,
    ReplayAvailabilityResponse,
    ReplayEventsResponse,
    ReplayFlightSummary,
    ReplayStateResponse,
    ReplayTrackResponse,
    SeekReplayRequest,
    SetReplaySpeedRequest,
    TrackDataOrigin,
)
from app.replay.replay_engine import ReplayEngine, _pt_ts, detect_gaps
from app.replay.track_recorder import TrackRecorder

router = APIRouter(tags=["replay"])

track_repo = TrackRepository()
track_recorder = TrackRecorder(repository=track_repo)
replay_engine = ReplayEngine()


@router.get("/availability", response_model=ReplayAvailabilityResponse)
def get_replay_availability() -> ReplayAvailabilityResponse:
    sync_monitoring_events()
    flights = track_repo.list_flights()
    for fl in flights:
        ev_res = monitoring_repo.list_events(
            aircraft_id=fl.aircraft_id,
            simulation_id=fl.simulation_id,
            page=1,
            page_size=1,
        )
        fl.event_count = ev_res.total

    real_count = sum(1 for f in flights if f.data_origin == TrackDataOrigin.REAL)
    sim_count = sum(1 for f in flights if f.data_origin == TrackDataOrigin.SIMULATED)
    total_pts = track_repo.count_all()
    return ReplayAvailabilityResponse(
        has_recorded_data=total_pts > 0,
        total_points=total_pts,
        total_flights=len(flights),
        real_flights=real_count,
        simulated_flights=sim_count,
        flights=flights,
    )


@router.get("/flights", response_model=list[ReplayFlightSummary])
def list_replay_flights(
    aircraft_id: str | None = Query(default=None),
    simulation_id: str | None = Query(default=None),
    data_origin: TrackDataOrigin | None = Query(default=None),
    from_ts: str | None = Query(default=None),
    to_ts: str | None = Query(default=None),
) -> list[ReplayFlightSummary]:
    sync_monitoring_events()
    flights = track_repo.list_flights(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        data_origin=data_origin,
        from_ts=from_ts,
        to_ts=to_ts,
    )
    for fl in flights:
        ev_res = monitoring_repo.list_events(
            aircraft_id=fl.aircraft_id,
            simulation_id=fl.simulation_id,
            page=1,
            page_size=1,
        )
        fl.event_count = ev_res.total
    return flights


@router.get("/flights/{aircraft_id}/summary", response_model=ReplayFlightSummary)
def get_flight_replay_summary(
    aircraft_id: str,
    simulation_id: str | None = Query(default=None),
    data_origin: TrackDataOrigin | None = Query(default=None),
) -> ReplayFlightSummary:
    sync_monitoring_events()
    flights = track_repo.list_flights(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        data_origin=data_origin,
    )
    if not flights:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No recorded track data found for aircraft '{aircraft_id}'.",
        )
    fl = flights[0]
    ev_res = monitoring_repo.list_events(
        aircraft_id=fl.aircraft_id,
        simulation_id=fl.simulation_id,
        page=1,
        page_size=1,
    )
    fl.event_count = ev_res.total
    return fl


@router.get("/flights/{aircraft_id}/track", response_model=ReplayTrackResponse)
def get_flight_replay_track(
    aircraft_id: str,
    simulation_id: str | None = Query(default=None),
    data_origin: TrackDataOrigin | None = Query(default=None),
    from_ts: str | None = Query(default=None),
    to_ts: str | None = Query(default=None),
    sample_step: int = Query(default=1, ge=1, le=100),
    max_points: int | None = Query(default=None, ge=10, le=10000),
) -> ReplayTrackResponse:
    pts, total, effective_step = track_repo.get_track(
        aircraft_id,
        simulation_id=simulation_id,
        data_origin=data_origin,
        from_ts=from_ts,
        to_ts=to_ts,
        sample_step=sample_step,
        max_points=max_points,
    )
    if not pts:
        return ReplayTrackResponse(
            aircraft_id=aircraft_id,
            simulation_id=simulation_id,
            data_origin=data_origin,
            points=[],
            total_points=0,
            message="No recorded track observations found.",
        )

    origin = pts[0].data_origin
    threshold = (
        replay_engine.real_gap_threshold_seconds
        if origin == TrackDataOrigin.REAL
        else replay_engine.sim_gap_threshold_seconds
    )
    first_dt = _pt_ts(pts[0])
    last_dt = _pt_ts(pts[-1])
    duration = max(0.0, (last_dt - first_dt).total_seconds())

    return ReplayTrackResponse(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id or pts[0].simulation_id,
        data_origin=origin,
        points=pts,
        total_points=total,
        sampled=effective_step > 1,
        sample_step=effective_step,
        first_timestamp=first_dt,
        last_timestamp=last_dt,
        duration_seconds=round(duration, 2),
        gaps=detect_gaps(pts, threshold),
    )


@router.get("/flights/{aircraft_id}/events", response_model=ReplayEventsResponse)
def get_flight_replay_events(
    aircraft_id: str,
    simulation_id: str | None = Query(default=None),
    from_ts: str | None = Query(default=None),
    to_ts: str | None = Query(default=None),
) -> ReplayEventsResponse:
    sync_monitoring_events()
    res = monitoring_repo.list_events(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        from_ts=from_ts,
        to_ts=to_ts,
        order="asc",
        page=1,
        page_size=200,
    )
    return ReplayEventsResponse(
        aircraft_id=aircraft_id,
        simulation_id=simulation_id,
        events=res.items,
        total=res.total,
    )


@router.post("/session/load", response_model=ReplayStateResponse)
def load_replay_session(req: LoadReplayRequest) -> ReplayStateResponse:
    sync_monitoring_events()
    pts, _, _ = track_repo.get_track(
        req.aircraft_id,
        simulation_id=req.simulation_id,
        data_origin=req.data_origin,
        from_ts=req.from_ts,
        to_ts=req.to_ts,
    )
    if not pts:
        return replay_engine.load(
            req.aircraft_id,
            [],
            [],
            simulation_id=req.simulation_id,
            data_origin=req.data_origin,
        )

    resolved_sim = req.simulation_id or pts[0].simulation_id
    ev_res = monitoring_repo.list_events(
        aircraft_id=req.aircraft_id,
        simulation_id=resolved_sim,
        from_ts=req.from_ts,
        to_ts=req.to_ts,
        order="asc",
        page=1,
        page_size=200,
    )
    return replay_engine.load(
        req.aircraft_id,
        pts,
        ev_res.items,
        simulation_id=resolved_sim,
        data_origin=req.data_origin or pts[0].data_origin,
    )


@router.get("/session", response_model=ReplayStateResponse)
def get_replay_session() -> ReplayStateResponse:
    return replay_engine.snapshot()


@router.post("/session/seek", response_model=ReplayStateResponse)
def seek_replay_session(req: SeekReplayRequest) -> ReplayStateResponse:
    return replay_engine.seek(req.timestamp)


@router.patch("/session/speed", response_model=ReplayStateResponse)
def set_replay_speed(req: SetReplaySpeedRequest) -> ReplayStateResponse:
    try:
        return replay_engine.set_speed(req.speed_multiplier)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )


@router.post("/session/{action}", response_model=ReplayStateResponse)
def control_replay_session(action: str) -> ReplayStateResponse:
    actions = {
        "play": replay_engine.play,
        "pause": replay_engine.pause,
        "resume": replay_engine.resume,
        "stop": replay_engine.stop,
        "step-next": replay_engine.step_forward,
        "step-prev": replay_engine.step_backward,
    }
    fn = actions.get(action.lower())
    if fn is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown replay action '{action}'.",
        )
    return fn()
