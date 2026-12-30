"""Phase 10D tests: REAL failure effects, interpreter, randomizers, env & dedup fix."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.aviation.navigation_engine import NavigationEngine
from app.conditions.environment import ConditionsManager
from app.conditions.interpreter import InterpretFailureRequest, interpret_failure
from app.conditions.models import RandomizedConfig
from app.main import app
from app.models.safety import RiskLevel, TriggeredRule
from app.safety.engine import SafetyEngine
from app.simulation.engine import SimulationManager
from app.simulation.failure_catalog import (
    ImplementationStatus,
    list_failure_catalog,
)


def test_supported_failures_have_real_simulation_effects():
    # 1. FUEL_LEAK_AIRBORNE really burns 2.5x fuel
    mgr_base = SimulationManager(nav_engine=NavigationEngine())
    mgr_base.seed_default()
    base = mgr_base.get("sim-sg302")
    base.start()
    base.step(600.0)
    burn_base = 8000.0 - base.aircraft["SG302"].fuel_remaining_kg

    mgr_leak = SimulationManager(nav_engine=NavigationEngine())
    mgr_leak.seed_default()
    leak = mgr_leak.get("sim-sg302")
    leak.start()
    leak.inject_failure("SG302", "FUEL_LEAK_AIRBORNE", severity="CRITICAL", policy="DEGRADED_AIRBORNE")
    leak.step(600.0)
    burn_leak = 8000.0 - leak.aircraft["SG302"].fuel_remaining_kg
    assert burn_leak > burn_base * 2.3

    # 2. CABIN_PRESSURIZATION_LOSS really caps altitude at 10,000 ft
    mgr_cab = SimulationManager(nav_engine=NavigationEngine())
    mgr_cab.seed_default()
    cab = mgr_cab.get("sim-sg302")
    cab.start()
    cab.step(1200.0)  # climbs above 10,000 ft
    assert cab.aircraft["SG302"].altitude_ft > 10000.0
    cab.inject_failure("SG302", "CABIN_PRESSURIZATION_LOSS", severity="HIGH", policy="DEGRADED_AIRBORNE")
    cab.step(60.0)
    assert cab.aircraft["SG302"].altitude_ft == 10000.0

    # 3. ENGINE_PERF_DEGRADATION really reduces groundspeed to 78%
    mgr_deg = SimulationManager(nav_engine=NavigationEngine())
    mgr_deg.seed_default()
    deg = mgr_deg.get("sim-sg302")
    deg.start()
    deg.inject_failure("SG302", "ENGINE_PERF_DEGRADATION", severity="HIGH", policy="DEGRADED_AIRBORNE")
    deg.step(60.0)
    assert deg.aircraft["SG302"].groundspeed_kts == round(450.0 * 0.78, 1)


def test_distinct_safety_events_regression():
    cat = {c.failure_id: c for c in list_failure_catalog()}
    assert cat["ENGINE_FAULT_GROUND"].safety_event_type != cat["FUEL_LEAK_AIRBORNE"].safety_event_type

    se = SafetyEngine()
    se._record_event(
        "AI404",
        "sim-ai404",
        TriggeredRule(
            rule_id=cat["ENGINE_FAULT_GROUND"].safety_event_type,
            category="FAILURE",
            severity=RiskLevel.CRITICAL,
            score_contribution=60,
            reason="Ground engine fault",
        ),
        "SIMULATED",
    )
    se._record_event(
        "AI404",
        "sim-ai404",
        TriggeredRule(
            rule_id=cat["FUEL_LEAK_AIRBORNE"].safety_event_type,
            category="FAILURE",
            severity=RiskLevel.CRITICAL,
            score_contribution=60,
            reason="Airborne fuel leak",
        ),
        "SIMULATED",
    )
    ev_types = {e.event_type for e in se.list_events(aircraft_id="AI404")}
    assert "ENGINE_FAULT_GROUND" in ev_types
    assert "FUEL_LEAK_AIRBORNE" in ev_types


def test_interpreter_randomizer_and_unavailable_rejection():
    # Interpreter maps supported & unavailable cleanly
    res_sup = interpret_failure(
        InterpretFailureRequest(description="Fuel is leaking during cruise", flight_phase="CRUISE")
    )
    assert res_sup.failure_id == "FUEL_LEAK_AIRBORNE"
    assert res_sup.supported_for_injection is True

    res_unsup = interpret_failure(
        InterpretFailureRequest(description="The left engine has stopped working")
    )
    assert res_unsup.failure_id == "LEFT_ENGINE_FAILURE"
    assert res_unsup.implementation_status == ImplementationStatus.UNAVAILABLE.value
    assert res_unsup.supported_for_injection is False

    res_none = interpret_failure(InterpretFailureRequest(description="bananas on the wing"))
    assert res_none.ambiguous is True
    assert res_none.supported_for_injection is False

    # Randomizer disabled by default; zero events valid; cooldown & max enforced
    cm = ConditionsManager()
    assert cm.failure_random_config.enabled is False
    assert cm.env_random_config.enabled is False
    assert cm.maybe_select_random_failure(flight_phase="CRUISE", active_failure_ids=set()) is None

    cm.failure_random_config = RandomizedConfig(
        enabled=True, probability_per_check=0.0, max_events=1, cooldown_seconds=60.0
    )
    assert cm.maybe_select_random_failure(flight_phase="CRUISE", active_failure_ids=set(), seed=1) is None

    cm.failure_random_config = RandomizedConfig(
        enabled=True, probability_per_check=1.0, max_events=1, cooldown_seconds=60.0
    )
    t0 = datetime.now(tz=timezone.utc)
    picked = cm.maybe_select_random_failure(flight_phase="CRUISE", active_failure_ids=set(), seed=42, now=t0)
    assert picked is not None
    # Max events hit -> returns None
    assert (
        cm.maybe_select_random_failure(
            flight_phase="CRUISE", active_failure_ids=set(), seed=42, now=t0 + timedelta(seconds=120)
        )
        is None
    )

    # API rejects UNAVAILABLE failure with 422
    client = TestClient(app)
    r_unavail = client.post(
        "/api/simulations/sim-sg302/aircraft/SG302/failure",
        json={"failure_id": "LEFT_ENGINE_FAILURE"},
    )
    assert r_unavail.status_code == 422

    # Environmental event strictly SIMULATED & resolvable
    r_env = client.post(
        "/api/conditions/environment/events",
        json={"condition_id": "THUNDERSTORM_SIM", "scope": "VOHS"},
    )
    assert r_env.status_code == 201
    ev = r_env.json()
    assert ev["provenance"] == "SIMULATED"
    r_res = client.post(f"/api/conditions/environment/events/{ev['event_id']}/resolve")
    assert r_res.status_code == 200
    assert r_res.json()["active"] is False
