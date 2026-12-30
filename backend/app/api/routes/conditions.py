"""Phase 10D FastAPI routes for Failures & Conditions Centre."""

from fastapi import APIRouter, HTTPException, Query, status

from app.conditions.environment import ConditionsManager, list_env_catalog
from app.conditions.interpreter import (
    ConfirmInterpretationRequest,
    InterpretFailureRequest,
    UnifiedInterpretResponse,
    get_stored_interpretation,
    interpret_failure,
    mark_interpretation_confirmed,
)
from app.conditions.models import (
    EnvironmentalCatalogEntry,
    EnvironmentalEvent,
    InjectEnvEventRequest,
    RandomizedConfig,
    RandomizedStatusResponse,
)
from app.simulation.failure_catalog import list_failure_catalog

router = APIRouter(tags=["conditions"])
conditions_manager = ConditionsManager()


@router.get("/failures/catalogue")
def get_failures_catalogue(
    q: str | None = Query(default=None),
    component: str | None = Query(default=None),
) -> dict:
    items = list_failure_catalog()
    if component:
        comp = component.strip().upper()
        items = [i for i in items if i.component.upper() == comp]
    if q:
        term = q.strip().lower()
        items = [
            i
            for i in items
            if term in i.failure_id.lower()
            or term in i.display_name.lower()
            or term in i.component.lower()
            or term in i.description.lower()
        ]
    return {"items": [i.model_dump(mode="json") for i in items], "total": len(items)}


@router.post("/failures/interpret", response_model=UnifiedInterpretResponse)
def interpret_failure_description(
    req: InterpretFailureRequest,
) -> UnifiedInterpretResponse:
    return interpret_failure(req)


@router.post("/interpret", response_model=UnifiedInterpretResponse)
def interpret_unified_event(
    req: InterpretFailureRequest,
) -> UnifiedInterpretResponse:
    """Unified Phase 10D.1 interpreter (does NOT create any event)."""
    return interpret_failure(req)


@router.post("/interpret/confirm")
def confirm_interpreted_event(req: ConfirmInterpretationRequest) -> dict:
    """Explicitly confirm a stored interpretation and create the corresponding SIMULATED event."""
    interp = get_stored_interpretation(req.interpretation_id)
    if interp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interpretation '{req.interpretation_id}' not found.",
        )
    if interp.confirmed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Interpretation '{req.interpretation_id}' has already been confirmed.",
        )
    if interp.requires_clarification or interp.ambiguous or interp.confidence < 0.7:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Ambiguous or low-confidence interpretation requires clarification before confirmation.",
        )
    if not interp.supported_for_injection or not interp.canonical_event_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Event '{interp.canonical_event_id}' is not supported for injection.",
        )

    if interp.classification_group == "AIRCRAFT_FAILURE":
        from app.api.routes.simulations import inject_simulated_failure

        if not req.simulation_id or not req.aircraft_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="simulation_id and aircraft_id are required to confirm an AIRCRAFT_FAILURE.",
            )
        sim_state = inject_simulated_failure(
            req.simulation_id,
            req.aircraft_id,
            {"failure_id": interp.canonical_event_id},
        )
        mark_interpretation_confirmed(req.interpretation_id)
        return {
            "confirmed": True,
            "classification_group": interp.classification_group,
            "canonical_event_id": interp.canonical_event_id,
            "provenance": "SIMULATED",
            "simulation_id": sim_state.simulation_id,
        }

    # Environmental / wildlife / weather / airport event
    ev = conditions_manager.inject_env_event(
        interp.canonical_event_id,
        req.scope or "VOHS",
        simulation_id=req.simulation_id,
        description=interp.original_description,
    )
    mark_interpretation_confirmed(req.interpretation_id)
    return {
        "confirmed": True,
        "classification_group": interp.classification_group,
        "canonical_event_id": ev.condition_id,
        "event_id": ev.event_id,
        "provenance": ev.provenance,
        "support_status": interp.implementation_status,
    }


@router.get("/randomized/failures", response_model=RandomizedStatusResponse)
def get_randomized_failures_status() -> RandomizedStatusResponse:
    return RandomizedStatusResponse(
        kind="failure",
        config=conditions_manager.failure_random_config,
        events_generated=conditions_manager._failure_events_generated,
        last_check_at=conditions_manager._last_failure_check,
        last_event_at=conditions_manager._last_failure_event,
    )


@router.put("/randomized/failures", response_model=RandomizedStatusResponse)
def update_randomized_failures_config(
    cfg: RandomizedConfig,
) -> RandomizedStatusResponse:
    conditions_manager.failure_random_config = cfg
    return get_randomized_failures_status()


@router.get("/environment/catalogue", response_model=list[EnvironmentalCatalogEntry])
def get_environment_catalogue() -> list[EnvironmentalCatalogEntry]:
    return list_env_catalog()


@router.get("/environment/events", response_model=list[EnvironmentalEvent])
def list_environment_events(
    active_only: bool = Query(default=False),
) -> list[EnvironmentalEvent]:
    return conditions_manager.list_env_events(active_only=active_only)


@router.post(
    "/environment/events",
    response_model=EnvironmentalEvent,
    status_code=status.HTTP_201_CREATED,
)
def inject_environment_event(req: InjectEnvEventRequest) -> EnvironmentalEvent:
    try:
        return conditions_manager.inject_env_event(
            req.condition_id,
            req.scope,
            simulation_id=req.simulation_id,
            description=req.description,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )


@router.post("/environment/events/{event_id}/resolve", response_model=EnvironmentalEvent)
def resolve_environment_event(event_id: str) -> EnvironmentalEvent:
    ev = conditions_manager.resolve_env_event(event_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Environmental event '{event_id}' not found.",
        )
    return ev


@router.get("/randomized/environment", response_model=RandomizedStatusResponse)
def get_randomized_env_status() -> RandomizedStatusResponse:
    return RandomizedStatusResponse(
        kind="environment",
        config=conditions_manager.env_random_config,
        events_generated=conditions_manager._env_events_generated,
        last_check_at=conditions_manager._last_env_check,
        last_event_at=conditions_manager._last_env_event,
    )


@router.put("/randomized/environment", response_model=RandomizedStatusResponse)
def update_randomized_env_config(cfg: RandomizedConfig) -> RandomizedStatusResponse:
    conditions_manager.env_random_config = cfg
    return get_randomized_env_status()
