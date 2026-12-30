"""Unit tests for Phase 5 Dispatcher Decision & Approval Workflow."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.dispatch_repository import (
    DecisionValidationError,
    DispatchRepository,
    DuplicateDecisionError,
    InvalidDecisionTransitionError,
)
from app.main import app
from app.models.dispatch import DecisionStatus

client = TestClient(app)


def test_dispatch_repository_transactions_validation_and_history(tmp_path: Path) -> None:
    repo = DispatchRepository(db_path=tmp_path / "dispatch_test.db")

    # Create pending decision
    d1 = repo.create_pending(
        recommendation_id="rec-001",
        aircraft_id="SG302",
        dispatcher_id="disp-a",
        recommendation_title="Consider diversion to VOBL",
        recommendation_severity="HIGH",
        recommendation_category="DIVERSION_CONSIDERATION",
    )
    assert d1.decision_status == DecisionStatus.PENDING_REVIEW

    # Duplicate submission blocked
    with pytest.raises(DuplicateDecisionError):
        repo.create_pending(
            recommendation_id="rec-001",
            aircraft_id="SG302",
            dispatcher_id="disp-a",
        )

    # Reject without reason blocked
    with pytest.raises(DecisionValidationError):
        repo.apply_decision(
            decision_id=d1.decision_id,
            new_status=DecisionStatus.REJECTED,
            actor_id="disp-a",
            reason="",
        )

    # Approve succeeds & records immutable history
    approved = repo.apply_decision(
        decision_id=d1.decision_id,
        new_status=DecisionStatus.APPROVED,
        actor_id="disp-lead",
        reason="Weather verified clear",
    )
    assert approved is not None
    assert approved.decision_status == DecisionStatus.APPROVED

    # Cannot transition again after initial decision
    with pytest.raises(InvalidDecisionTransitionError):
        repo.apply_decision(
            decision_id=d1.decision_id,
            new_status=DecisionStatus.REJECTED,
            actor_id="disp-lead",
            reason="Changed mind",
        )

    hist = repo.get_history(d1.decision_id)
    assert len(hist) == 2
    assert hist[0].new_status == "PENDING_REVIEW"
    assert hist[1].new_status == "APPROVED"
    assert hist[1].actor_id == "disp-lead"

    # Modification request requires notes
    d2 = repo.create_pending(
        recommendation_id="rec-002",
        aircraft_id="SG302",
        dispatcher_id="disp-a",
    )
    with pytest.raises(DecisionValidationError):
        repo.apply_decision(
            decision_id=d2.decision_id,
            new_status=DecisionStatus.MODIFICATION_REQUESTED,
            actor_id="disp-a",
            notes="",
        )
    mod = repo.apply_decision(
        decision_id=d2.decision_id,
        new_status=DecisionStatus.MODIFICATION_REQUESTED,
        actor_id="disp-a",
        reason="Check alternate",
        notes="Evaluate VOMM runway length first",
    )
    assert mod is not None
    assert mod.decision_status == DecisionStatus.MODIFICATION_REQUESTED


def test_dispatch_api_workflow() -> None:
    # Missing recommendation returns 404
    missing = client.post(
        "/api/dispatch/decisions",
        json={"recommendation_id": "rec-does-not-exist", "dispatcher_id": "disp-1"},
    )
    assert missing.status_code == 404

    # Generate a real recommendation from Phase 4
    assess = client.post("/api/decision-support/assess/SG302", json={})
    assert assess.status_code == 200
    rec_id = assess.json()["items"][0]["recommendation_id"]

    # Create pending decision
    created = client.post(
        "/api/dispatch/decisions",
        json={"recommendation_id": rec_id, "dispatcher_id": "disp-api"},
    )
    assert created.status_code == 201
    dec_id = created.json()["decision_id"]

    # Duplicate returns 409
    dup = client.post(
        "/api/dispatch/decisions",
        json={"recommendation_id": rec_id, "dispatcher_id": "disp-api"},
    )
    assert dup.status_code == 409

    # Reject with reason
    upd = client.patch(
        f"/api/dispatch/decisions/{dec_id}",
        json={
            "decision_status": "REJECTED",
            "actor_id": "disp-supervisor",
            "decision_reason": "Routine advisory — no action needed",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["decision_status"] == "REJECTED"

    # History & summary
    hist = client.get(f"/api/dispatch/decisions/{dec_id}/history")
    assert hist.status_code == 200
    assert hist.json()["total"] == 2

    summ = client.get("/api/dispatch/summary")
    assert summ.status_code == 200
    assert summ.json()["rejected_count"] >= 1
