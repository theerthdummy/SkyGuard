"""Phase 10H.2 + 10H.3 FastAPI routes for LangGraph supervisor, resume & controlled execution."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.agentic.service import (
    DecisionValidationError,
    WorkflowConflictError,
    WorkflowNotFoundError,
)
from app.api.routes.simulations import manager as sim_manager
from app.core.config import settings

router = APIRouter(tags=["agentic"])


class DispatcherDecisionBody(BaseModel):
    action: str = Field(..., description="APPROVE | MODIFY | REJECT | HOLD")
    actor: str = Field(default="operator-local-demo", min_length=1, max_length=64)
    selected_alternate: str | None = Field(default=None, max_length=16)
    reason: str | None = Field(default=None, max_length=500)
    simulation_run_id: str | None = None
    source_event_id: str | None = None


class ExecuteBody(BaseModel):
    actor: str = Field(default="operator-local-demo", min_length=1, max_length=64)


def _get_service(request: Request):
    svc = getattr(request.app.state, "agentic_service", None)
    if svc is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agentic supervisor service is not initialized.",
        )
    return svc


@router.get("/status")
async def get_agentic_status(request: Request) -> dict:
    svc = getattr(request.app.state, "agentic_service", None)
    if svc is None:
        return {
            "enabled": settings.langgraph_checkpoint_enabled,
            "provider": "uninitialized",
            "durable": False,
            "available": False,
            "tracked_workflows": 0,
            "human_approval_interrupt": "enabled",
            "approval_resume_implemented": True,
            "autonomous_execution": False,
        }
    return {"enabled": settings.langgraph_checkpoint_enabled, **svc.status_summary()}


@router.get("/workflows")
async def list_agentic_workflows(request: Request) -> dict:
    svc = _get_service(request)
    items = await svc.alist_workflows()
    return {"items": items, "total": len(items)}


@router.get("/workflows/{thread_id}")
async def get_agentic_workflow(thread_id: str, request: Request) -> dict:
    svc = _get_service(request)
    ws = await svc.aget_workflow_state(thread_id)
    if ws is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow '{thread_id}' not found.",
        )
    return ws


@router.get("/workflows/{thread_id}/approval")
async def get_agentic_pending_approval(thread_id: str, request: Request) -> dict:
    svc = _get_service(request)
    kind, payload = await svc.aget_pending_approval(thread_id)
    if kind == "missing":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow '{thread_id}' not found.",
        )
    if kind != "pending" or payload is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Workflow '{thread_id}' is not currently paused at human approval gate.",
        )
    return {
        "thread_id": thread_id,
        "workflow_status": "PENDING_APPROVAL",
        "approval_required": True,
        "approval_payload": payload,
    }


@router.post("/workflows/{thread_id}/decision")
async def submit_agentic_decision(
    thread_id: str,
    body: DispatcherDecisionBody,
    request: Request,
) -> dict:
    svc = _get_service(request)
    try:
        return await svc.submit_decision(
            thread_id,
            action=body.action,
            actor=body.actor,
            selected_alternate=body.selected_alternate,
            reason=body.reason,
            simulation_run_id=body.simulation_run_id,
            source_event_id=body.source_event_id,
        )
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except DecisionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )


@router.post("/workflows/{thread_id}/execute")
async def execute_agentic_diversion(
    thread_id: str,
    request: Request,
    body: ExecuteBody | None = None,
) -> dict:
    svc = _get_service(request)
    actor = body.actor if body else "operator-local-demo"
    try:
        return await svc.execute_diversion(thread_id, sim_manager, actor=actor)
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/workflows/{thread_id}/history")
async def get_agentic_workflow_history(thread_id: str, request: Request) -> dict:
    svc = _get_service(request)
    items = svc.get_history(thread_id)
    return {"thread_id": thread_id, "items": items, "total": len(items)}
