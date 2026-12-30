"""Phase 9 FastAPI routes for Event-Triggered Diversion Decision Engine."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.monitoring import monitoring_repo
from app.api.routes.weather import weather_service
from app.database.airport_db_repository import AirportDBRepository
from app.diversion.models import (
    DiversionAnalysis,
    DiversionAnalysisStatus,
    DiversionDecisionRequest,
    DiversionStatusResponse,
)
from app.diversion.repository import DiversionRepository
from app.diversion.service import DiversionService

router = APIRouter(tags=["diversion"])

diversion_repo = DiversionRepository()
diversion_service = DiversionService(
    repository=diversion_repo,
    airport_repo=AirportDBRepository(),
    weather_service=weather_service,
    monitoring_repo=monitoring_repo,
)


@router.get("/status", response_model=DiversionStatusResponse)
def get_diversion_status() -> DiversionStatusResponse:
    return diversion_service.status_summary()


@router.get("/analyses", response_model=list[DiversionAnalysis])
def list_diversion_analyses(
    aircraft_id: str | None = Query(default=None),
    analysis_status: DiversionAnalysisStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[DiversionAnalysis]:
    return diversion_repo.list_analyses(
        aircraft_id=aircraft_id,
        status=analysis_status,
        limit=limit,
    )


@router.get("/analyses/{analysis_id}", response_model=DiversionAnalysis)
def get_diversion_analysis(analysis_id: str) -> DiversionAnalysis:
    rec = diversion_repo.get(analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Diversion analysis '{analysis_id}' not found.",
        )
    return rec


@router.get("/aircraft/{aircraft_id}", response_model=list[DiversionAnalysis])
def list_aircraft_diversion_analyses(aircraft_id: str) -> list[DiversionAnalysis]:
    return diversion_repo.list_analyses(aircraft_id=aircraft_id, limit=50)


@router.get("/analyses/{analysis_id}/candidates")
def get_analysis_candidates(analysis_id: str) -> dict:
    rec = diversion_repo.get(analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Diversion analysis '{analysis_id}' not found.",
        )
    return {
        "analysis_id": rec.analysis_id,
        "recommended_candidate_ident": rec.recommended_candidate_ident,
        "recommendation_note": rec.recommendation_note,
        "candidates": [c.model_dump(mode="json") for c in rec.candidates],
    }


@router.post("/analyses/{analysis_id}/reassess", response_model=DiversionAnalysis)
def reassess_diversion_analysis(analysis_id: str) -> DiversionAnalysis:
    rec = diversion_service.reassess(analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Diversion analysis '{analysis_id}' not found.",
        )
    return rec


@router.patch("/analyses/{analysis_id}/decision", response_model=DiversionAnalysis)
def apply_diversion_decision(
    analysis_id: str, req: DiversionDecisionRequest
) -> DiversionAnalysis:
    try:
        rec = diversion_service.apply_decision(analysis_id, req)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Diversion analysis '{analysis_id}' not found.",
        )
    return rec


@router.post("/analyses/{analysis_id}/execute")
def execute_approved_diversion(analysis_id: str) -> dict:
    """Execute an APPROVED diversion analysis on its exact simulation run.

    Strictly forbids execution of non-approved or stale-run analyses.
    """
    from app.api.routes.simulations import manager as sim_manager

    rec = diversion_repo.get(analysis_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Diversion analysis '{analysis_id}' not found.",
        )
    if rec.status != DiversionAnalysisStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only APPROVED analyses can be executed (current status: {rec.status.value}).",
        )
    if not rec.simulation_id or not rec.selected_candidate_ident:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Approved analysis is missing simulation_id or selected_candidate_ident.",
        )
    inst = sim_manager.get(rec.simulation_id)
    if inst is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Simulation '{rec.simulation_id}' not found.",
        )
    if rec.simulation_run_id and inst.run_id != rec.simulation_run_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Stale diversion rejected: analysis belongs to run '{rec.simulation_run_id}', "
                f"current run is '{inst.run_id}'."
            ),
        )
    ac = sim_manager.divert_aircraft(
        simulation_id=rec.simulation_id,
        aircraft_id=rec.aircraft_id,
        destination_ident=rec.selected_candidate_ident,
        reason=rec.decision_reason or "Approved Phase 9 diversion executed by dispatcher",
    )
    if ac is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Could not divert aircraft '{rec.aircraft_id}' to '{rec.selected_candidate_ident}'.",
        )
    return {
        "executed": True,
        "analysis_id": rec.analysis_id,
        "simulation_id": rec.simulation_id,
        "run_id": inst.run_id,
        "aircraft_id": ac.aircraft_id,
        "new_destination": ac.destination_icao,
        "distance_remaining_nm": ac.distance_remaining_nm,
        "heading_deg": ac.heading_deg,
    }
