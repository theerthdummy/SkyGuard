"""Phase 5 FastAPI routes for Dispatcher Decision & Approval Workflow."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.decision_support import service as decision_support_service
from app.api.routes.simulations import manager as sim_manager
from app.database.dispatch_repository import (
    DecisionValidationError,
    DispatchRepository,
    DuplicateDecisionError,
    InvalidDecisionTransitionError,
)
from app.models.dispatch import (
    CreateDecisionRequest,
    DecisionHistoryResponse,
    DecisionListResponse,
    DecisionRecord,
    DecisionStatus,
    DecisionSummaryResponse,
    UpdateDecisionRequest,
)

router = APIRouter(tags=["dispatch"])
dispatch_repo = DispatchRepository()


@router.get("/summary", response_model=DecisionSummaryResponse)
def get_dispatch_summary() -> DecisionSummaryResponse:
    return dispatch_repo.summary()


@router.post(
    "/decisions",
    response_model=DecisionRecord,
    status_code=status.HTTP_201_CREATED,
)
def create_decision(req: CreateDecisionRequest) -> DecisionRecord:
    rec = decision_support_service.get_recommendation(req.recommendation_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recommendation '{req.recommendation_id}' not found.",
        )

    try:
        return dispatch_repo.create_pending(
            recommendation_id=rec.recommendation_id,
            aircraft_id=req.aircraft_id or rec.aircraft_id,
            dispatcher_id=req.dispatcher_id,
            safety_event_id=req.safety_event_id,
            simulation_id=req.simulation_id or rec.simulation_id,
            dispatcher_notes=req.dispatcher_notes,
            recommendation_title=rec.title,
            recommendation_category=rec.category.value,
            recommendation_severity=rec.severity.value,
            highlight_airport_ident=rec.highlight_airport_ident,
        )
    except DuplicateDecisionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/decisions", response_model=DecisionListResponse)
def list_decisions(
    aircraft_id: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    decision_status: DecisionStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> DecisionListResponse:
    return dispatch_repo.list_decisions(
        aircraft_id=aircraft_id,
        severity=severity,
        category=category,
        status=decision_status,
        page=page,
        page_size=page_size,
    )


@router.get("/decisions/{decision_id}", response_model=DecisionRecord)
def get_decision(decision_id: str) -> DecisionRecord:
    rec = dispatch_repo.get(decision_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Decision '{decision_id}' not found.",
        )
    return rec


@router.patch("/decisions/{decision_id}", response_model=DecisionRecord)
def update_decision(decision_id: str, req: UpdateDecisionRequest) -> DecisionRecord:
    try:
        updated = dispatch_repo.apply_decision(
            decision_id=decision_id,
            new_status=req.decision_status,
            actor_id=req.actor_id,
            reason=req.decision_reason,
            notes=req.dispatcher_notes,
        )
    except InvalidDecisionTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except DecisionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )

    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Decision '{decision_id}' not found.",
        )

    # When a dispatcher approves a diversion/route recommendation with a target airport,
    # immediately execute the diversion on the active simulated aircraft.
    if (
        updated.decision_status == DecisionStatus.APPROVED
        and updated.highlight_airport_ident
        and updated.simulation_id
    ):
        sim_manager.divert_aircraft(
            simulation_id=updated.simulation_id,
            aircraft_id=updated.aircraft_id,
            destination_ident=updated.highlight_airport_ident,
            reason=req.decision_reason,
        )

    return updated


@router.get("/decisions/{decision_id}/history", response_model=DecisionHistoryResponse)
def get_decision_history(decision_id: str) -> DecisionHistoryResponse:
    rec = dispatch_repo.get(decision_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Decision '{decision_id}' not found.",
        )
    hist = dispatch_repo.get_history(decision_id)
    return DecisionHistoryResponse(
        decision_id=decision_id,
        history=hist,
        total=len(hist),
    )
