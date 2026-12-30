"""Canonical component-level aircraft failure catalogue (Phase 10D).

CRITICAL: Only entries marked implementation_status='SUPPORTED' have real,
implemented simulation-state effects in SimulationInstance.step() and may be
injected. PARTIAL and UNAVAILABLE entries are transparently listed and strictly
rejected on injection. Every SUPPORTED entry has its OWN distinct
safety_event_type to prevent Safety Engine deduplication collisions.
"""

from enum import Enum
from pydantic import BaseModel


class ImplementationStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


class FailureCatalogEntry(BaseModel):
    failure_id: str
    component: str  # ENGINE, FUEL, HYDRAULICS, ELECTRICAL, CABIN, FLIGHT_CONTROLS, LANDING, INSTRUMENTS
    display_name: str
    description: str
    severity: str  # MODERATE, HIGH, CRITICAL
    policy: str  # GROUND_ONLY, TAKEOFF_PROHIBITING, DEGRADED_AIRBORNE
    eligible_phases: list[str]
    aircraft_compatibility: str = "ALL_SIMULATED"
    prohibits_takeoff: bool = False
    safety_event_type: str
    expected_effect: str
    required_response: str
    implementation_status: ImplementationStatus = ImplementationStatus.UNAVAILABLE
    # Real simulation-state modifiers (applied in SimulationInstance.step)
    fuel_burn_multiplier: float = 1.0
    speed_factor: float = 1.0
    altitude_cap_ft: float | None = None
    source: str = "SIMULATED"


ALL_AIRBORNE_PHASES = ["TAKEOFF", "CLIMB", "CRUISE", "DESCENT", "APPROACH", "LANDING"]
GROUND_PHASES = ["PARKED", "TAXI"]
ALL_PHASES = GROUND_PHASES + ALL_AIRBORNE_PHASES

FAILURE_CATALOG: dict[str, FailureCatalogEntry] = {
    # --- SUPPORTED (real deterministic simulation-state effects!) ---
    "ENGINE_FAULT_GROUND": FailureCatalogEntry(
        failure_id="ENGINE_FAULT_GROUND",
        component="ENGINE",
        display_name="Engine Fault (Ground)",
        description="Engine anomaly detected on ground prior to departure.",
        severity="CRITICAL",
        policy="TAKEOFF_PROHIBITING",
        eligible_phases=GROUND_PHASES,
        prohibits_takeoff=True,
        safety_event_type="ENGINE_FAULT_GROUND",
        expected_effect="Grounds aircraft (grounded_by_failure=true); blocks TAKEOFF and holds GS=0 kt until cleared.",
        required_response="Hold on ground, inspect engine, clear fault or cancel departure.",
        implementation_status=ImplementationStatus.SUPPORTED,
    ),
    "FUEL_LEAK_AIRBORNE": FailureCatalogEntry(
        failure_id="FUEL_LEAK_AIRBORNE",
        component="FUEL",
        display_name="Fuel Leak / High Burn",
        description="Abnormal fuel depletion rate while airborne.",
        severity="CRITICAL",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_AIRBORNE_PHASES,
        prohibits_takeoff=False,
        safety_event_type="FUEL_LEAK_AIRBORNE",
        expected_effect="Multiplies active fuel burn rate by 2.5x inside simulation step; accelerates fuel exhaustion.",
        required_response="Assess remaining endurance and evaluate suitable diversion airports including origin.",
        implementation_status=ImplementationStatus.SUPPORTED,
        fuel_burn_multiplier=2.5,
    ),
    "CABIN_PRESSURIZATION_LOSS": FailureCatalogEntry(
        failure_id="CABIN_PRESSURIZATION_LOSS",
        component="CABIN",
        display_name="Cabin Pressurization Loss",
        description="Loss of cabin pressurization requiring emergency descent to lower altitude.",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=["CLIMB", "CRUISE", "DESCENT"],
        prohibits_takeoff=False,
        safety_event_type="CABIN_PRESSURIZATION_LOSS",
        expected_effect="Caps aircraft altitude at 10,000 ft inside simulation step (emergency descent profile).",
        required_response="Descend to safe altitude and review diversion options.",
        implementation_status=ImplementationStatus.SUPPORTED,
        altitude_cap_ft=10000.0,
    ),
    "ENGINE_PERF_DEGRADATION": FailureCatalogEntry(
        failure_id="ENGINE_PERF_DEGRADATION",
        component="ENGINE",
        display_name="Engine Performance Degradation",
        description="Reduced thrust / degraded engine efficiency during flight.",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_AIRBORNE_PHASES,
        prohibits_takeoff=False,
        safety_event_type="ENGINE_PERF_DEGRADATION",
        expected_effect="Reduces cruise groundspeed to 78% of nominal inside simulation step; increases flight time.",
        required_response="Monitor fuel margin and evaluate route continuation vs diversion.",
        implementation_status=ImplementationStatus.SUPPORTED,
        speed_factor=0.78,
    ),
    "HYDRAULIC_CAUTION_GROUND": FailureCatalogEntry(
        failure_id="HYDRAULIC_CAUTION_GROUND",
        component="HYDRAULICS",
        display_name="Hydraulic Caution (Ground)",
        description="Minor hydraulic indication on ground (non-grounding caution).",
        severity="MODERATE",
        policy="GROUND_ONLY",
        eligible_phases=GROUND_PHASES,
        prohibits_takeoff=False,
        safety_event_type="HYDRAULIC_CAUTION_GROUND",
        expected_effect="Logs active ground caution without prohibiting takeoff; visible in Safety & Monitoring.",
        required_response="Acknowledge caution and verify system before departure.",
        implementation_status=ImplementationStatus.SUPPORTED,
    ),
    # --- PARTIAL / UNAVAILABLE (honestly marked; injection rejected!) ---
    "LEFT_ENGINE_FAILURE": FailureCatalogEntry(
        failure_id="LEFT_ENGINE_FAILURE",
        component="ENGINE",
        display_name="Left Engine Failure",
        description="In-flight shutdown of left engine (asymmetric thrust model not implemented).",
        severity="CRITICAL",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_AIRBORNE_PHASES,
        safety_event_type="LEFT_ENGINE_FAILURE",
        expected_effect="Not implemented: multi-engine asymmetric thrust physics unavailable.",
        required_response="Use Engine Performance Degradation for supported thrust-loss simulation.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "RIGHT_ENGINE_FAILURE": FailureCatalogEntry(
        failure_id="RIGHT_ENGINE_FAILURE",
        component="ENGINE",
        display_name="Right Engine Failure",
        description="In-flight shutdown of right engine (asymmetric thrust model not implemented).",
        severity="CRITICAL",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_AIRBORNE_PHASES,
        safety_event_type="RIGHT_ENGINE_FAILURE",
        expected_effect="Not implemented: multi-engine asymmetric thrust physics unavailable.",
        required_response="Use Engine Performance Degradation for supported thrust-loss simulation.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "ENGINE_FIRE": FailureCatalogEntry(
        failure_id="ENGINE_FIRE",
        component="ENGINE",
        display_name="Engine Fire",
        description="Engine fire indication (thermal/fire-suppression physics not implemented).",
        severity="CRITICAL",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_PHASES,
        safety_event_type="ENGINE_FIRE",
        expected_effect="Not implemented in simulation physics.",
        required_response="Unavailable for injection.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "HYDRAULIC_PRESSURE_LOSS": FailureCatalogEntry(
        failure_id="HYDRAULIC_PRESSURE_LOSS",
        component="HYDRAULICS",
        display_name="Hydraulic Pressure Loss",
        description="Airborne hydraulic system pressure loss (control-surface physics not implemented).",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_AIRBORNE_PHASES,
        safety_event_type="HYDRAULIC_PRESSURE_LOSS",
        expected_effect="Not implemented in simulation physics.",
        required_response="Unavailable for injection.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "GENERATOR_FAILURE": FailureCatalogEntry(
        failure_id="GENERATOR_FAILURE",
        component="ELECTRICAL",
        display_name="Generator Failure",
        description="Primary electrical generator loss (electrical bus simulation not implemented).",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_PHASES,
        safety_event_type="GENERATOR_FAILURE",
        expected_effect="Not implemented in simulation physics.",
        required_response="Unavailable for injection.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "FLAP_MALFUNCTION": FailureCatalogEntry(
        failure_id="FLAP_MALFUNCTION",
        component="FLIGHT_CONTROLS",
        display_name="Flap Malfunction",
        description="Flap deployment fault (aerodynamic lift/drag model not implemented).",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=["TAKEOFF", "APPROACH", "LANDING"],
        safety_event_type="FLAP_MALFUNCTION",
        expected_effect="Not implemented in simulation physics.",
        required_response="Unavailable for injection.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "LANDING_GEAR_MALFUNCTION": FailureCatalogEntry(
        failure_id="LANDING_GEAR_MALFUNCTION",
        component="LANDING",
        display_name="Landing Gear Malfunction",
        description="Landing gear extension/retraction fault (not implemented).",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=["APPROACH", "LANDING"],
        safety_event_type="LANDING_GEAR_MALFUNCTION",
        expected_effect="Not implemented in simulation physics.",
        required_response="Unavailable for injection.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
    "AIRSPEED_INDICATION_FAILURE": FailureCatalogEntry(
        failure_id="AIRSPEED_INDICATION_FAILURE",
        component="INSTRUMENTS",
        display_name="Airspeed Indication Failure",
        description="Pitot/airspeed instrument fault (sensor fault model not implemented).",
        severity="HIGH",
        policy="DEGRADED_AIRBORNE",
        eligible_phases=ALL_AIRBORNE_PHASES,
        safety_event_type="AIRSPEED_INDICATION_FAILURE",
        expected_effect="Not implemented in simulation physics.",
        required_response="Unavailable for injection.",
        implementation_status=ImplementationStatus.UNAVAILABLE,
    ),
}


def list_failure_catalog() -> list[FailureCatalogEntry]:
    return list(FAILURE_CATALOG.values())


def get_failure_entry(failure_id: str) -> FailureCatalogEntry | None:
    return FAILURE_CATALOG.get(failure_id.strip().upper())
