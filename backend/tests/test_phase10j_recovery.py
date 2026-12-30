"""Phase 10J tests for In-Flight Recoverable Failures & Tactical Resolution."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.conditions.recovery.recovery_catalog import list_recoverable_catalog
from app.conditions.recovery.recovery_models import (
    CorrectiveActionType,
    RecoverableFailureId,
    RecoveryLifecycleStatus,
)
from app.conditions.recovery.recovery_service import (
    RecoveryConflictError,
    RecoveryService,
)
from app.conditions.recovery.recovery_validator import validate_corrective_action
from app.main import app


def _make_multi_aircraft_sim():
    ac1 = MagicMock()
    ac1.aircraft_id = "SG302"
    ac1.callsign = "SG302"
    ac1.latitude = 17.24
    ac1.longitude = 78.43
    ac1.altitude_ft = 25000.0
    ac1.heading_deg = 90.0
    ac1.groundspeed_kts = 420.0
    ac1.destination_icao = "VIDP"

    ac2 = MagicMock()
    ac2.aircraft_id = "AI404"
    ac2.callsign = "AI404"
    ac2.latitude = 17.25
    ac2.longitude = 78.44
    ac2.altitude_ft = 25500.0
    ac2.heading_deg = 270.0
    ac2.groundspeed_kts = 430.0
    ac2.destination_icao = "VABB"

    inst = MagicMock()
    inst.run_id = "run-rec-1"
    inst.aircraft = {"SG302": ac1, "AI404": ac2}

    mgr = MagicMock()
    mgr.get.side_effect = lambda sid: inst if sid == "sim-multi" else None
    return mgr, inst, ac1, ac2


def test_all_six_recoverable_failures_and_transponder_tcas_distinct() -> None:
    cat = list_recoverable_catalog()
    assert len(cat) == 6
    assert all(e.category == "IN_FLIGHT_RECOVERABLE" for e in cat)
    assert all(e.triggers_emergency_diversion is False for e in cat)

    mgr, _inst, ac1, _ac2 = _make_multi_aircraft_sim()
    svc = RecoveryService()

    xp = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.TRANSPONDER_FAILURE_AIRBORNE)
    assert xp.subsystem_state["transponder_status"] == "FAILED"
    assert xp.subsystem_state["tcas_status"] == "OPERATIONAL"  # DISTINCT!
    assert xp.triggers_emergency_diversion is False
    assert ac1.destination_icao == "VIDP"
    assert len(xp.nearby_traffic) == 1
    assert xp.nearby_traffic[0].aircraft_id == "AI404"

    tcas = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.TCAS_FAILURE_AIRBORNE)
    assert tcas.subsystem_state["tcas_status"] == "FAILED"
    assert tcas.subsystem_state["transponder_status"] == "OPERATIONAL"  # DISTINCT!
    assert tcas.triggers_emergency_diversion is False

    gnss = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.GNSS_DEGRADATION_AIRBORNE)
    assert gnss.subsystem_state["gnss_status"] == "DEGRADED"
    assert gnss.subsystem_state["position_reliable"] is False

    radio = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.RADIO_COMMUNICATION_FAILURE_AIRBORNE)
    assert radio.subsystem_state["radio_status"] == "UNAVAILABLE"

    alt_s = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE)
    assert alt_s.subsystem_state["altitude_reliable"] is False

    wx_r = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.WEATHER_RADAR_FAILURE_AIRBORNE)
    assert wx_r.subsystem_state["onboard_weather_radar_status"] == "FAILED"
    assert wx_r.available_data["external_weather_distinct"] is True


def test_validator_rejects_stale_unreliable_altitude_and_conflicts() -> None:
    cur = {"latitude": 17.24, "longitude": 78.43, "altitude_ft": 25000.0, "heading_deg": 90.0}

    # Stale state rejected
    stale = validate_corrective_action(
        action_type=CorrectiveActionType.ADJUST_HEADING,
        current_state=cur,
        proposed_state={"heading_deg": 110.0},
        subsystem_state={"position_reliable": True, "altitude_reliable": True},
        stale=True,
    )
    assert stale.valid is False
    assert any("stale" in r.lower() for r in stale.rejection_reasons)

    # Unreliable altitude blocks ADJUST_ALTITUDE
    unrel_alt = validate_corrective_action(
        action_type=CorrectiveActionType.ADJUST_ALTITUDE,
        current_state=cur,
        proposed_state={"altitude_ft": 27000.0},
        subsystem_state={"position_reliable": True, "altitude_reliable": False},
    )
    assert unrel_alt.valid is False
    assert any("altitude" in r.lower() for r in unrel_alt.rejection_reasons)

    # Conflict blocks maneuver
    conflict = validate_corrective_action(
        action_type=CorrectiveActionType.ADJUST_ALTITUDE,
        current_state=cur,
        proposed_state={"altitude_ft": 25500.0},
        subsystem_state={"position_reliable": True, "altitude_reliable": True},
        nearby_aircraft=[
            {"aircraft_id": "AI404", "latitude": 17.25, "longitude": 78.44, "altitude_ft": 25500.0}
        ],
    )
    assert conflict.valid is False
    assert any("conflict" in r.lower() for r in conflict.rejection_reasons)


def test_full_lifecycle_reject_and_escalation() -> None:
    mgr, _inst, ac1, _ac2 = _make_multi_aircraft_sim()
    safety_cb = MagicMock()
    fake_safety = MagicMock()
    fake_safety._lock = MagicMock()
    fake_safety._events = {}
    fake_safety.on_event_created = safety_cb
    svc = RecoveryService(safety_engine=fake_safety)

    # Full happy path -> RESOLVED without changing destination!
    cond = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.TRANSPONDER_FAILURE_AIRBORNE)
    assert cond.status == RecoveryLifecycleStatus.CORRECTIVE_ACTION_PROPOSED
    svc.request_resolution(cond.condition_id)
    assert cond.status == RecoveryLifecycleStatus.AWAITING_APPROVAL
    restore_act = next(a for a in cond.proposed_actions if a.action_type == CorrectiveActionType.RESTORE_SYSTEM)
    svc.approve_action(cond.condition_id, restore_act.action_id, "op-1", "Restore simulated transponder")
    assert cond.status == RecoveryLifecycleStatus.APPROVED
    done = svc.execute_action(cond.condition_id, mgr, "op-1")
    assert done.status == RecoveryLifecycleStatus.RESOLVED
    assert done.subsystem_state["transponder_status"] == "OPERATIONAL"
    assert ac1.destination_icao == "VIDP"  # No emergency diversion!
    assert safety_cb.call_count == 0  # Recoverable injection never triggered emergency diversion callback

    # Reject requires reason and stays in history
    c2 = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.WEATHER_RADAR_FAILURE_AIRBORNE)
    with pytest.raises(RecoveryConflictError):
        svc.reject_action(c2.condition_id, "op-1", "")
    rej = svc.reject_action(c2.condition_id, "op-1", "External weather sufficient")
    assert rej.status == RecoveryLifecycleStatus.REJECTED
    assert any(h.action == "REJECT" for h in rej.history)

    # Explicit escalation invokes SafetyEngine emergency pathway
    c3 = svc.inject(mgr, "sim-multi", "SG302", RecoverableFailureId.RADIO_COMMUNICATION_FAILURE_AIRBORNE)
    esc = svc.escalate(c3.condition_id, "op-1", "Loss of comm persisted")
    assert esc.status == RecoveryLifecycleStatus.ESCALATED
    assert safety_cb.call_count == 1


def test_recovery_api_catalogue_and_404() -> None:
    client = TestClient(app)
    cat = client.get("/api/recovery/catalogue")
    assert cat.status_code == 200
    assert cat.json()["total"] == 6

    missing = client.get("/api/recovery/conditions/rec-missing")
    assert missing.status_code == 404
