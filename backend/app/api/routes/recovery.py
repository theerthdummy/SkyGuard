"""Phase 10J FastAPI routes for In-Flight Recoverable Failures & Tactical Resolution."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from app.api.routes.safety import safety_engine
from app.api.routes.simulations import manager as sim_manager
from app.conditions.recovery.comprehensive_catalog import (
    ScenarioImplementationStatus,
    get_catalogue_statistics,
    get_comprehensive_scenario,
    list_comprehensive_scenarios,
)
from app.conditions.recovery.recovery_catalog import list_recoverable_catalog
from app.conditions.recovery.recovery_repository import RecoveryRepository
from app.conditions.recovery.recovery_models import (
    EscalateRecoveryRequest,
    InjectRecoverableRequest,
    RecoverableCondition,
    RecoveryDecisionRequest,
)
from app.conditions.recovery.recovery_service import (
    RecoveryConflictError,
    RecoveryNotFoundError,
    RecoveryService,
)

router = APIRouter(tags=["recovery"])
recovery_service = RecoveryService(safety_engine=safety_engine)
recovery_repo = RecoveryRepository()


class InjectScenarioRequest(BaseModel):
    scenario_id: str
    simulation_id: str | None = None
    aircraft_id: str | None = None


@router.get("/catalogue/comprehensive")
def get_comprehensive_catalogue(
    category: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    implementation_status: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict:
    items = list_comprehensive_scenarios(
        category=category,
        classification=classification,
        implementation_status=implementation_status,
        q=q,
    )
    return {
        "items": [i.model_dump(mode="json") for i in items],
        "total": len(items),
        "stats": get_catalogue_statistics(),
    }


@router.get("/catalogue/stats")
def get_comprehensive_catalogue_stats() -> dict:
    return get_catalogue_statistics()


@router.post("/scenarios/inject", status_code=status.HTTP_201_CREATED)
def inject_comprehensive_scenario(req: InjectScenarioRequest) -> dict:
    import uuid
    from app.conditions.recovery.recovery_models import RecoverableFailureId

    entry = get_comprehensive_scenario(req.scenario_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{req.scenario_id}' not found in comprehensive catalogue.",
        )
    if entry.implementation_status == ScenarioImplementationStatus.CATALOGUE_ONLY:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Scenario '{entry.scenario_id}' ({entry.name}) is CATALOGUE_ONLY and cannot be "
                "injected until simulation effects are implemented."
            ),
        )

    # Delegate to the full RecoveryService lifecycle when mapped to a legacy recoverable ID
    run_id = None
    linked_condition_id = None
    if req.simulation_id and req.aircraft_id and entry.legacy_id:
        if entry.legacy_id in RecoverableFailureId._value2member_map_:
            cond = recovery_service.inject(
                sim_manager,
                req.simulation_id,
                req.aircraft_id,
                RecoverableFailureId(entry.legacy_id),
            )
            run_id = cond.simulation_run_id
            linked_condition_id = cond.condition_id
        else:
            inst = sim_manager.get(req.simulation_id)
            run_id = inst.run_id if inst is not None else None
    elif req.simulation_id:
        inst = sim_manager.get(req.simulation_id)
        run_id = inst.run_id if inst is not None else None

    inc_id = f"inc-{uuid.uuid4().hex[:10]}"
    rec = {
        "incident_id": inc_id,
        "scenario_id": entry.scenario_id,
        "simulation_id": req.simulation_id,
        "simulation_run_id": run_id,
        "aircraft_id": req.aircraft_id,
        "category": entry.category.value,
        "classification": entry.classification.value,
        "implementation_status": entry.implementation_status.value,
        "severity": entry.severity,
        "status": "ACTIVE" if entry.implementation_status == ScenarioImplementationStatus.IMPLEMENTED else "ASSESSED_PARTIAL",
        "state_flags": dict(entry.state_flags),
        "damage_status": entry.state_flags.get("damage_status"),
        "triggers_auto_diversion": False,
        "linked_condition_id": linked_condition_id,
    }
    recovery_repo.save_incident(rec)
    recovery_repo.append_audit(
        inc_id,
        "SYSTEM",
        "SCENARIO_INJECTED",
        rec["status"],
        f"{entry.scenario_id} ({entry.implementation_status.value}) — no automatic diversion.",
    )
    return rec


@router.get("/incidents")
def list_recovery_incidents(limit: int = Query(default=100, ge=1, le=500)) -> dict:
    items = recovery_repo.list_incidents(limit=limit)
    return {"items": items, "total": len(items)}


@router.get("/stats")
def get_recovery_platform_stats() -> dict:
    return {
        "catalogue": get_catalogue_statistics(),
        "incidents": recovery_repo.stats(),
        "active_recoverable_conditions": len(recovery_service.list_conditions()),
    }


@router.get("/catalogue")
def get_recoverable_catalogue() -> dict:
    items = [e.model_dump(mode="json") for e in list_recoverable_catalog()]
    return {"items": items, "total": len(items)}


@router.post("/inject", response_model=RecoverableCondition, status_code=status.HTTP_201_CREATED)
def inject_recoverable_failure(req: InjectRecoverableRequest) -> RecoverableCondition:
    try:
        return recovery_service.inject(
            sim_manager,
            req.simulation_id,
            req.aircraft_id,
            req.failure_id,
        )
    except RecoveryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/conditions")
def list_recoverable_conditions() -> dict:
    items = [c.model_dump(mode="json") for c in recovery_service.list_conditions()]
    return {"items": items, "total": len(items)}


@router.get("/conditions/{condition_id}", response_model=RecoverableCondition)
def get_recoverable_condition(condition_id: str) -> RecoverableCondition:
    cond = recovery_service.get(condition_id)
    if cond is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recoverable condition '{condition_id}' not found.",
        )
    return cond


@router.post("/conditions/{condition_id}/request-resolution", response_model=RecoverableCondition)
def request_resolution(condition_id: str) -> RecoverableCondition:
    try:
        return recovery_service.request_resolution(condition_id)
    except RecoveryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except RecoveryConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/conditions/{condition_id}/approve", response_model=RecoverableCondition)
def approve_recovery_action(condition_id: str, req: RecoveryDecisionRequest) -> RecoverableCondition:
    try:
        return recovery_service.approve_action(
            condition_id, req.action_id, req.actor, req.reason
        )
    except RecoveryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except RecoveryConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/conditions/{condition_id}/reject", response_model=RecoverableCondition)
def reject_recovery_action(condition_id: str, req: RecoveryDecisionRequest) -> RecoverableCondition:
    try:
        return recovery_service.reject_action(condition_id, req.actor, req.reason)
    except RecoveryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except RecoveryConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/conditions/{condition_id}/execute", response_model=RecoverableCondition)
def execute_recovery_action(
    condition_id: str, req: RecoveryDecisionRequest | None = None
) -> RecoverableCondition:
    actor = req.actor if req else "operator-local-demo"
    try:
        return recovery_service.execute_action(condition_id, sim_manager, actor=actor)
    except RecoveryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except RecoveryConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/conditions/{condition_id}/escalate", response_model=RecoverableCondition)
def escalate_recovery_condition(
    condition_id: str, req: EscalateRecoveryRequest
) -> RecoverableCondition:
    try:
        return recovery_service.escalate(condition_id, req.actor, req.reason)
    except RecoveryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/conditions/{condition_id}/history")
def get_recovery_history(condition_id: str) -> dict:
    cond = recovery_service.get(condition_id)
    if cond is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recoverable condition '{condition_id}' not found.",
        )
    return {
        "condition_id": condition_id,
        "items": [h.model_dump(mode="json") for h in cond.history],
        "total": len(cond.history),
    }
