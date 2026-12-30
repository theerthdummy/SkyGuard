"""Comprehensive 77-scenario SkyGuard Aviation Failure & Condition Catalogue (Phase 10J).

Honesty invariant:
  - IMPLEMENTED: real deterministic simulation-state effects AND tested recovery lifecycle.
  - PARTIAL: detection/assessment & state flags exist, full automated recovery lifecycle incomplete.
  - CATALOGUE_ONLY: defined for reference completeness; NOT yet physically simulated (injection rejected with 422).

Preserves all Phase 10D failure IDs and Phase 10J recoverable IDs via ``legacy_id``.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ScenarioCategory(str, Enum):
    NAVIGATION_AVIONICS = "NAVIGATION_AVIONICS"
    AIRCRAFT_SYSTEMS_ELECTRICAL = "AIRCRAFT_SYSTEMS_ELECTRICAL"
    ENGINE_PERFORMANCE = "ENGINE_PERFORMANCE"
    WEATHER_ENVIRONMENT = "WEATHER_ENVIRONMENT"
    TRAFFIC_AIRSPACE = "TRAFFIC_AIRSPACE"
    COMMUNICATION = "COMMUNICATION"
    WILDLIFE_EXTERNAL = "WILDLIFE_EXTERNAL"
    AIRPORT_APPROACH = "AIRPORT_APPROACH"


class RecoverabilityClass(str, Enum):
    RECOVERABLE = "RECOVERABLE"
    DEGRADED_OPERATION = "DEGRADED_OPERATION"
    ESCALATION_REQUIRED = "ESCALATION_REQUIRED"
    IMMEDIATE_EMERGENCY = "IMMEDIATE_EMERGENCY"
    INFORMATIONAL = "INFORMATIONAL"


class ScenarioImplementationStatus(str, Enum):
    IMPLEMENTED = "IMPLEMENTED"
    PARTIAL = "PARTIAL"
    CATALOGUE_ONLY = "CATALOGUE_ONLY"


class ConditionType(str, Enum):
    AIRCRAFT_FAILURE = "AIRCRAFT_FAILURE"
    WEATHER_HAZARD = "WEATHER_HAZARD"
    TRAFFIC_EVENT = "TRAFFIC_EVENT"
    COMMUNICATION_FAILURE = "COMMUNICATION_FAILURE"
    EXTERNAL_HAZARD = "EXTERNAL_HAZARD"
    AIRPORT_CONDITION = "AIRPORT_CONDITION"


class ComprehensiveScenarioEntry(BaseModel):
    scenario_id: str
    name: str
    category: ScenarioCategory
    condition_type: ConditionType
    description: str
    affected_systems: list[str]
    simulation_effects: list[str]
    severity: str  # INFO, LOW, MODERATE, HIGH, CRITICAL
    classification: RecoverabilityClass
    implementation_status: ScenarioImplementationStatus
    data_requirements: list[str] = Field(default_factory=lambda: ["simulated_telemetry"])
    dependencies: list[str] = Field(default_factory=list)
    recovery_strategy: list[str] = Field(default_factory=list)
    escalation_conditions: list[str] = Field(default_factory=list)
    requires_dispatcher_approval: bool = True
    multi_aircraft_capable: bool = False
    legacy_id: str | None = None
    triggers_auto_diversion: bool = False
    state_flags: dict[str, Any] = Field(default_factory=dict)


def _e(
    sid: str,
    name: str,
    cat: ScenarioCategory,
    ctype: ConditionType,
    desc: str,
    systems: list[str],
    effects: list[str],
    sev: str,
    cls: RecoverabilityClass,
    impl: ScenarioImplementationStatus,
    strategy: list[str],
    *,
    legacy: str | None = None,
    multi: bool = False,
    flags: dict[str, Any] | None = None,
    escalation: list[str] | None = None,
    approval: bool = True,
) -> ComprehensiveScenarioEntry:
    return ComprehensiveScenarioEntry(
        scenario_id=sid,
        name=name,
        category=cat,
        condition_type=ctype,
        description=desc,
        affected_systems=systems,
        simulation_effects=effects,
        severity=sev,
        classification=cls,
        implementation_status=impl,
        recovery_strategy=strategy,
        escalation_conditions=escalation or ["Persisting condition or compounding failure"],
        requires_dispatcher_approval=approval,
        multi_aircraft_capable=multi,
        legacy_id=legacy,
        triggers_auto_diversion=False,
        state_flags=flags or {},
    )


NAV = ScenarioCategory.NAVIGATION_AVIONICS
SYS = ScenarioCategory.AIRCRAFT_SYSTEMS_ELECTRICAL
ENG = ScenarioCategory.ENGINE_PERFORMANCE
WX = ScenarioCategory.WEATHER_ENVIRONMENT
TRF = ScenarioCategory.TRAFFIC_AIRSPACE
COM = ScenarioCategory.COMMUNICATION
EXT = ScenarioCategory.WILDLIFE_EXTERNAL
APT = ScenarioCategory.AIRPORT_APPROACH

IMP = ScenarioImplementationStatus.IMPLEMENTED
PAR = ScenarioImplementationStatus.PARTIAL
CAT = ScenarioImplementationStatus.CATALOGUE_ONLY

REC = RecoverabilityClass.RECOVERABLE
DEG = RecoverabilityClass.DEGRADED_OPERATION
ESC = RecoverabilityClass.ESCALATION_REQUIRED
EMR = RecoverabilityClass.IMMEDIATE_EMERGENCY
INF = RecoverabilityClass.INFORMATIONAL

ALL_SCENARIOS: list[ComprehensiveScenarioEntry] = [
    # --- Navigation & Avionics (16) ---
    _e("NAV-01", "GNSS/GPS degradation", NAV, ConditionType.AIRCRAFT_FAILURE, "Degraded satellite navigation accuracy.", ["GNSS"], ["gnss_status=DEGRADED", "position_reliable=False"], "MODERATE", REC, IMP, ["REASSESS_NAVIGATION", "RESTORE_SYSTEM", "HOLD_SIMULATED_TRAJECTORY"], legacy="GNSS_DEGRADATION_AIRBORNE", flags={"gnss_status": "DEGRADED", "position_reliable": False}),
    _e("NAV-02", "Complete GPS signal loss", NAV, ConditionType.AIRCRAFT_FAILURE, "Complete loss of simulated GNSS positioning.", ["GNSS"], ["gnss_status=LOST", "position_reliable=False"], "HIGH", DEG, PAR, ["REASSESS_NAVIGATION", "MONITOR_CONDITION"], flags={"gnss_status": "LOST", "position_reliable": False}),
    _e("NAV-03", "VOR receiver failure", NAV, ConditionType.AIRCRAFT_FAILURE, "VOR radio navigation source unavailable.", ["VOR"], ["vor_status=FAILED"], "LOW", REC, PAR, ["REASSESS_NAVIGATION", "RESTORE_SYSTEM"], flags={"vor_status": "FAILED"}),
    _e("NAV-04", "DME receiver failure", NAV, ConditionType.AIRCRAFT_FAILURE, "Distance Measuring Equipment unavailable.", ["DME"], ["dme_status=FAILED"], "LOW", REC, CAT, ["MONITOR_CONDITION"]),
    _e("NAV-05", "FMS degradation", NAV, ConditionType.AIRCRAFT_FAILURE, "Flight Management System degraded.", ["FMS"], ["fms_status=DEGRADED"], "MODERATE", DEG, CAT, ["REASSESS_NAVIGATION", "MONITOR_CONDITION"]),
    _e("NAV-06", "IRS/INS disagreement", NAV, ConditionType.AIRCRAFT_FAILURE, "Inertial reference systems disagree.", ["IRS"], ["irs_status=DISAGREEMENT"], "HIGH", DEG, CAT, ["VALIDATE_SENSOR", "MONITOR_CONDITION"]),
    _e("NAV-07", "Heading indicator disagreement", NAV, ConditionType.AIRCRAFT_FAILURE, "Heading sources disagree.", ["HEADING_INDICATOR"], ["heading_reliable=False"], "MODERATE", REC, PAR, ["VALIDATE_SENSOR", "RESTORE_SYSTEM"], flags={"heading_reliable": False}),
    _e("NAV-08", "Pitot-static system degradation", NAV, ConditionType.AIRCRAFT_FAILURE, "Airspeed/altitude inputs unreliable.", ["PITOT_STATIC"], ["airspeed_reliable=False", "altitude_reliable=False"], "HIGH", ESC, PAR, ["VALIDATE_SENSOR", "HOLD_SIMULATED_TRAJECTORY"], flags={"airspeed_reliable": False, "altitude_reliable": False}),
    _e("NAV-09", "Airspeed sensor disagreement", NAV, ConditionType.AIRCRAFT_FAILURE, "Airspeed indicators disagree.", ["AIRSPEED_SENSOR"], ["airspeed_reliable=False"], "HIGH", DEG, PAR, ["VALIDATE_SENSOR", "HOLD_SIMULATED_TRAJECTORY"], flags={"airspeed_reliable": False}),
    _e("NAV-10", "Barometric altitude disagreement", NAV, ConditionType.AIRCRAFT_FAILURE, "Independent altitude sources disagree.", ["ALTITUDE_SENSOR"], ["altitude_sensor_status=DISAGREEMENT", "altitude_reliable=False"], "HIGH", REC, IMP, ["VALIDATE_SENSOR", "RESTORE_SYSTEM", "HOLD_SIMULATED_TRAJECTORY"], legacy="ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE", flags={"altitude_sensor_status": "DISAGREEMENT", "altitude_reliable": False}),
    _e("NAV-11", "Radio altimeter failure", NAV, ConditionType.AIRCRAFT_FAILURE, "Radio altimeter unavailable.", ["RADIO_ALTIMETER"], ["radalt_status=FAILED"], "MODERATE", DEG, CAT, ["MONITOR_CONDITION"]),
    _e("NAV-12", "Autopilot disengagement", NAV, ConditionType.AIRCRAFT_FAILURE, "Autopilot disengaged; manual mode simulated.", ["AUTOPILOT"], ["autopilot_status=DISENGAGED"], "MODERATE", REC, IMP, ["RESTORE_SYSTEM", "HOLD_SIMULATED_TRAJECTORY"], flags={"autopilot_status": "DISENGAGED"}),
    _e("NAV-13", "Flight director failure", NAV, ConditionType.AIRCRAFT_FAILURE, "Flight director guidance unavailable.", ["FLIGHT_DIRECTOR"], ["fd_status=FAILED"], "LOW", REC, CAT, ["MONITOR_CONDITION"]),
    _e("NAV-14", "Navigation database inconsistency", NAV, ConditionType.AIRCRAFT_FAILURE, "Nav DB mismatch detected.", ["NAV_DB"], ["nav_db_status=INCONSISTENT"], "MODERATE", DEG, CAT, ["REASSESS_NAVIGATION"]),
    _e("NAV-15", "Transponder failure", NAV, ConditionType.AIRCRAFT_FAILURE, "Transponder stops surveillance reporting (distinct from TCAS).", ["TRANSPONDER"], ["transponder_status=FAILED", "surveillance_confidence=LOW"], "MODERATE", REC, IMP, ["RESTORE_SYSTEM", "ADJUST_HEADING", "HOLD_SIMULATED_TRAJECTORY"], legacy="TRANSPONDER_FAILURE_AIRBORNE", multi=True, flags={"transponder_status": "FAILED", "tcas_status": "OPERATIONAL", "surveillance_confidence": "LOW"}),
    _e("NAV-16", "TCAS failure", NAV, ConditionType.AIRCRAFT_FAILURE, "TCAS TA/RA capability unavailable (distinct from transponder).", ["TCAS"], ["tcas_status=FAILED", "surveillance_confidence=DEGRADED_TA_RA_LOST"], "HIGH", REC, IMP, ["ADJUST_HEADING", "ADJUST_ALTITUDE", "HOLD_SIMULATED_TRAJECTORY", "RESTORE_SYSTEM"], legacy="TCAS_FAILURE_AIRBORNE", multi=True, flags={"tcas_status": "FAILED", "transponder_status": "OPERATIONAL", "surveillance_confidence": "DEGRADED_TA_RA_LOST"}),

    # --- Aircraft Systems & Electrical (16) ---
    _e("SYS-01", "Electrical generator degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Reduced electrical generation redundancy.", ["ELECTRICAL"], ["electrical_redundancy=DEGRADED"], "MODERATE", REC, PAR, ["RESTORE_SYSTEM", "MONITOR_CONDITION"], flags={"electrical_redundancy": "DEGRADED"}),
    _e("SYS-02", "Battery degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Reduced standby battery capacity.", ["ELECTRICAL"], ["battery_status=DEGRADED"], "MODERATE", DEG, CAT, ["MONITOR_CONDITION"]),
    _e("SYS-03", "Electrical bus failure", SYS, ConditionType.AIRCRAFT_FAILURE, "Primary electrical bus offline.", ["ELECTRICAL"], ["bus_status=FAILED"], "HIGH", ESC, CAT, ["ESCALATE_TO_SAFETY"]),
    _e("SYS-04", "Hydraulic system degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Reduced hydraulic redundancy.", ["HYDRAULICS"], ["hydraulic_status=DEGRADED"], "MODERATE", REC, IMP, ["RESTORE_SYSTEM", "MONITOR_CONDITION"], legacy="HYDRAULIC_CAUTION_GROUND", flags={"hydraulic_status": "DEGRADED"}),
    _e("SYS-05", "Hydraulic pressure fluctuation", SYS, ConditionType.AIRCRAFT_FAILURE, "Intermittent hydraulic pressure fluctuation.", ["HYDRAULICS"], ["hydraulic_pressure=FLUCTUATING"], "MODERATE", DEG, CAT, ["MONITOR_CONDITION"]),
    _e("SYS-06", "Cabin pressurization degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Cabin pressurization loss capped at 10,000 ft.", ["CABIN"], ["altitude_cap_ft=10000"], "HIGH", EMR, IMP, ["ADJUST_ALTITUDE", "REQUEST_DIVERSION_ASSESSMENT"], legacy="CABIN_PRESSURIZATION_LOSS", flags={"pressurization_status": "DEGRADED", "altitude_cap_ft": 10000}),
    _e("SYS-07", "Air conditioning pack failure", SYS, ConditionType.AIRCRAFT_FAILURE, "Single ECS pack offline.", ["ECS"], ["ac_pack_status=FAILED"], "LOW", REC, CAT, ["MONITOR_CONDITION"]),
    _e("SYS-08", "Bleed air system degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Reduced bleed air supply.", ["BLEED_AIR"], ["bleed_air_status=DEGRADED"], "MODERATE", DEG, CAT, ["MONITOR_CONDITION"]),
    _e("SYS-09", "Anti-ice system degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Reduced anti-ice capability.", ["ANTI_ICE"], ["anti_ice_status=DEGRADED"], "HIGH", DEG, CAT, ["REASSESS_WEATHER", "MONITOR_CONDITION"]),
    _e("SYS-10", "Engine oil pressure warning", SYS, ConditionType.AIRCRAFT_FAILURE, "Low engine oil pressure indication.", ["ENGINE"], ["oil_pressure_warning=True"], "HIGH", ESC, CAT, ["ESCALATE_TO_SAFETY"]),
    _e("SYS-11", "Engine oil temperature warning", SYS, ConditionType.AIRCRAFT_FAILURE, "High engine oil temperature indication.", ["ENGINE"], ["oil_temp_warning=True"], "HIGH", ESC, CAT, ["MONITOR_CONDITION", "ESCALATE_TO_SAFETY"]),
    _e("SYS-12", "Fuel pump degradation", SYS, ConditionType.AIRCRAFT_FAILURE, "Fuel boost pump degraded.", ["FUEL"], ["fuel_pump_status=DEGRADED"], "MODERATE", DEG, CAT, ["MONITOR_CONDITION"]),
    _e("SYS-13", "Fuel quantity sensor disagreement", SYS, ConditionType.AIRCRAFT_FAILURE, "Fuel quantity indicators disagree; mass kept UNKNOWN.", ["FUEL"], ["fuel_quantity_reliable=False"], "HIGH", DEG, PAR, ["VALIDATE_SENSOR", "MONITOR_CONDITION"], flags={"fuel_quantity_reliable": False}),
    _e("SYS-14", "Fuel imbalance", SYS, ConditionType.AIRCRAFT_FAILURE, "Left/right simulated fuel imbalance flagged without inventing fuel mass.", ["FUEL"], ["fuel_imbalance=True"], "MODERATE", REC, PAR, ["MONITOR_CONDITION", "REASSESS_AIRCRAFT_STATE"], flags={"fuel_imbalance": True}),
    _e("SYS-15", "Landing gear indication disagreement", SYS, ConditionType.AIRCRAFT_FAILURE, "Landing gear position sensors disagree.", ["LANDING_GEAR"], ["gear_indication_reliable=False"], "HIGH", ESC, CAT, ["VALIDATE_SENSOR", "ESCALATE_TO_SAFETY"]),
    _e("SYS-16", "Flap position indication disagreement", SYS, ConditionType.AIRCRAFT_FAILURE, "Flap position indicators disagree.", ["FLIGHT_CONTROLS"], ["flap_indication_reliable=False"], "HIGH", ESC, CAT, ["VALIDATE_SENSOR", "ESCALATE_TO_SAFETY"]),

    # --- Engine & Performance (8) ---
    _e("ENG-01", "Engine performance degradation", ENG, ConditionType.AIRCRAFT_FAILURE, "Reduced thrust / 78% cruise groundspeed.", ["ENGINE"], ["speed_factor=0.78"], "HIGH", DEG, IMP, ["REASSESS_ROUTE", "MONITOR_CONDITION", "REQUEST_DIVERSION_ASSESSMENT"], legacy="ENGINE_PERF_DEGRADATION", flags={"engine_perf_status": "DEGRADED", "speed_factor": 0.78}),
    _e("ENG-02", "Engine vibration warning", ENG, ConditionType.AIRCRAFT_FAILURE, "Elevated simulated engine vibration.", ["ENGINE"], ["engine_vibration=WARNING"], "MODERATE", DEG, PAR, ["MONITOR_CONDITION", "ESCALATE_TO_SAFETY"], flags={"engine_vibration": "WARNING"}),
    _e("ENG-03", "Engine temperature warning", ENG, ConditionType.AIRCRAFT_FAILURE, "Elevated simulated EGT warning.", ["ENGINE"], ["engine_temp_warning=True"], "HIGH", ESC, CAT, ["ESCALATE_TO_SAFETY"]),
    _e("ENG-04", "Engine thrust asymmetry", ENG, ConditionType.AIRCRAFT_FAILURE, "Asymmetric simulated thrust.", ["ENGINE"], ["thrust_asymmetry=True"], "HIGH", ESC, CAT, ["ESCALATE_TO_SAFETY"]),
    _e("ENG-05", "Reduced climb performance", ENG, ConditionType.AIRCRAFT_FAILURE, "Reduced simulated climb rate.", ["PERFORMANCE"], ["climb_degraded=True"], "MODERATE", DEG, CAT, ["REASSESS_ROUTE"]),
    _e("ENG-06", "Reduced cruise performance", ENG, ConditionType.AIRCRAFT_FAILURE, "Reduced simulated cruise efficiency.", ["PERFORMANCE"], ["cruise_degraded=True"], "MODERATE", DEG, CAT, ["REASSESS_ROUTE"]),
    _e("ENG-07", "Increased fuel consumption", ENG, ConditionType.AIRCRAFT_FAILURE, "Fuel leak / 2.5x fuel burn multiplier.", ["FUEL", "ENGINE"], ["fuel_burn_multiplier=2.5"], "CRITICAL", EMR, IMP, ["REQUEST_DIVERSION_ASSESSMENT", "ESCALATE_TO_SAFETY"], legacy="FUEL_LEAK_AIRBORNE", flags={"fuel_burn_multiplier": 2.5}),
    _e("ENG-08", "Engine sensor disagreement", ENG, ConditionType.AIRCRAFT_FAILURE, "Disagreement between engine telemetry sensors.", ["ENGINE"], ["engine_sensor_reliable=False"], "MODERATE", DEG, CAT, ["VALIDATE_SENSOR"]),

    # --- Weather & Environment (12) ---
    _e("WX-01", "Unexpected turbulence", WX, ConditionType.WEATHER_HAZARD, "Moderate simulated turbulence encounter.", ["WEATHER"], ["turbulence=MODERATE"], "MODERATE", REC, PAR, ["REASSESS_WEATHER", "ADJUST_ALTITUDE"], flags={"turbulence": "MODERATE"}),
    _e("WX-02", "Severe turbulence encounter", WX, ConditionType.WEATHER_HAZARD, "Severe simulated turbulence.", ["WEATHER"], ["turbulence=SEVERE"], "HIGH", ESC, PAR, ["REASSESS_WEATHER", "ADJUST_ALTITUDE", "ESCALATE_TO_SAFETY"], flags={"turbulence": "SEVERE"}),
    _e("WX-03", "Airframe icing", WX, ConditionType.WEATHER_HAZARD, "Simulated airframe icing exposure.", ["WEATHER", "ANTI_ICE"], ["icing=ACTIVE"], "MODERATE", DEG, PAR, ["REASSESS_WEATHER", "ADJUST_ALTITUDE"], flags={"icing": "ACTIVE"}),
    _e("WX-04", "Rapid icing accumulation", WX, ConditionType.WEATHER_HAZARD, "Severe icing accumulation rate.", ["WEATHER", "ANTI_ICE"], ["icing=SEVERE"], "HIGH", ESC, CAT, ["REASSESS_WEATHER", "ESCALATE_TO_SAFETY"]),
    _e("WX-05", "Convective weather encounter", WX, ConditionType.WEATHER_HAZARD, "Onboard radar unavailable/convective deviation check.", ["WEATHER_RADAR"], ["onboard_weather_radar_status=FAILED"], "LOW", REC, IMP, ["REASSESS_ROUTE", "ADJUST_HEADING", "RESTORE_SYSTEM"], legacy="WEATHER_RADAR_FAILURE_AIRBORNE", flags={"onboard_weather_radar_status": "FAILED"}),
    _e("WX-06", "Wind shear warning", WX, ConditionType.WEATHER_HAZARD, "Simulated wind shear alert.", ["WEATHER"], ["wind_shear=WARNING"], "HIGH", ESC, CAT, ["REASSESS_WEATHER"]),
    _e("WX-07", "Microburst proximity", WX, ConditionType.WEATHER_HAZARD, "Microburst hazard reported nearby.", ["WEATHER"], ["microburst=PROXIMITY"], "CRITICAL", EMR, CAT, ["ESCALATE_TO_SAFETY"]),
    _e("WX-08", "Destination visibility deterioration", WX, ConditionType.WEATHER_HAZARD, "Low visibility developing at destination.", ["WEATHER"], ["dest_vis_degraded=True"], "MODERATE", DEG, PAR, ["REASSESS_WEATHER", "REASSESS_ROUTE"], flags={"dest_vis_degraded": True}),
    _e("WX-09", "Destination crosswind deterioration", WX, ConditionType.WEATHER_HAZARD, "Strong crosswind at destination.", ["WEATHER"], ["dest_xwind_degraded=True"], "MODERATE", DEG, CAT, ["REASSESS_WEATHER"]),
    _e("WX-10", "Unexpected headwind increase", WX, ConditionType.WEATHER_HAZARD, "Stronger headwind impacting fuel margin.", ["WEATHER"], ["headwind_increase=True"], "LOW", INF, CAT, ["REASSESS_ROUTE"]),
    _e("WX-11", "Unexpected tailwind increase", WX, ConditionType.WEATHER_HAZARD, "Increased tailwind altering ETA.", ["WEATHER"], ["tailwind_increase=True"], "LOW", INF, CAT, ["MONITOR_CONDITION"]),
    _e("WX-12", "Volcanic ash encounter", WX, ConditionType.WEATHER_HAZARD, "Volcanic ash cloud encounter.", ["WEATHER", "ENGINE"], ["volcanic_ash=ENCOUNTER"], "CRITICAL", EMR, CAT, ["ESCALATE_TO_SAFETY", "REQUEST_DIVERSION_ASSESSMENT"]),

    # --- Traffic & Airspace (8) ---
    _e("TRF-01", "Traffic conflict detected", TRF, ConditionType.TRAFFIC_EVENT, "Simulated proximity conflict with another aircraft.", ["TRAFFIC"], ["traffic_conflict=ACTIVE"], "HIGH", REC, IMP, ["REASSESS_TRAFFIC", "ADJUST_HEADING", "ADJUST_ALTITUDE"], multi=True, flags={"traffic_conflict": "ACTIVE"}),
    _e("TRF-02", "Loss of traffic surveillance", TRF, ConditionType.TRAFFIC_EVENT, "Traffic feed unavailable or interrupted.", ["SURVEILLANCE"], ["surveillance_status=LOST"], "HIGH", DEG, PAR, ["REASSESS_TRAFFIC", "HOLD_SIMULATED_TRAJECTORY"], multi=True, flags={"surveillance_status": "LOST"}),
    _e("TRF-03", "Transponder-dependent visibility degradation", TRF, ConditionType.TRAFFIC_EVENT, "Reduced traffic visibility from transponder loss.", ["SURVEILLANCE"], ["transponder_vis=DEGRADED"], "MODERATE", REC, PAR, ["REASSESS_TRAFFIC"], multi=True, flags={"transponder_vis": "DEGRADED"}),
    _e("TRF-04", "TCAS unavailable", TRF, ConditionType.TRAFFIC_EVENT, "TCAS unavailable across encounter sector.", ["TCAS"], ["tcas_status=UNAVAILABLE"], "HIGH", DEG, PAR, ["REASSESS_TRAFFIC"], multi=True, flags={"tcas_status": "UNAVAILABLE"}),
    _e("TRF-05", "Unexpected aircraft convergence", TRF, ConditionType.TRAFFIC_EVENT, "Converging simulated aircraft tracks.", ["TRAFFIC"], ["convergence=DETECTED"], "HIGH", REC, PAR, ["REASSESS_TRAFFIC", "ADJUST_HEADING"], multi=True, flags={"convergence": "DETECTED"}),
    _e("TRF-06", "Restricted airspace intersection", TRF, ConditionType.TRAFFIC_EVENT, "Planned route intersects restricted airspace.", ["AIRSPACE"], ["restricted_airspace=INTERSECT"], "MODERATE", DEG, CAT, ["REASSESS_ROUTE"]),
    _e("TRF-07", "Route congestion", TRF, ConditionType.TRAFFIC_EVENT, "Elevated traffic density along route.", ["AIRSPACE"], ["congestion=HIGH"], "LOW", INF, CAT, ["MONITOR_CONDITION"], multi=True),
    _e("TRF-08", "Traffic data becoming stale", TRF, ConditionType.TRAFFIC_EVENT, "Traffic observation age exceeds freshness threshold.", ["SURVEILLANCE"], ["traffic_data_stale=True"], "MODERATE", DEG, PAR, ["MONITOR_CONDITION"], flags={"traffic_data_stale": True}),

    # --- Communication (5) ---
    _e("COM-01", "Radio communication degradation", COM, ConditionType.COMMUNICATION_FAILURE, "Degraded simulated voice radio quality.", ["RADIO"], ["radio_status=DEGRADED"], "MODERATE", REC, PAR, ["RESTORE_SYSTEM", "MONITOR_CONDITION"], flags={"radio_status": "DEGRADED"}),
    _e("COM-02", "Complete simulated radio loss", COM, ConditionType.COMMUNICATION_FAILURE, "Complete simulated radio outage.", ["RADIO"], ["radio_status=UNAVAILABLE"], "HIGH", REC, IMP, ["RESTORE_SYSTEM", "HOLD_SIMULATED_TRAJECTORY"], legacy="RADIO_COMMUNICATION_FAILURE_AIRBORNE", flags={"radio_status": "UNAVAILABLE"}),
    _e("COM-03", "Alternate radio failure", COM, ConditionType.COMMUNICATION_FAILURE, "Backup radio unavailable.", ["RADIO"], ["alt_radio_status=FAILED"], "MODERATE", DEG, CAT, ["MONITOR_CONDITION"]),
    _e("COM-04", "Intermittent communication", COM, ConditionType.COMMUNICATION_FAILURE, "Dropouts in simulated comms.", ["RADIO"], ["radio_status=INTERMITTENT"], "MODERATE", REC, CAT, ["MONITOR_CONDITION"]),
    _e("COM-05", "Communication frequency mismatch", COM, ConditionType.COMMUNICATION_FAILURE, "Tuned frequency mismatch.", ["RADIO"], ["freq_mismatch=True"], "LOW", REC, CAT, ["RESTORE_SYSTEM"]),

    # --- Wildlife & External Hazards (6) ---
    _e("EXT-01", "Bird strike without confirmed damage", EXT, ConditionType.EXTERNAL_HAZARD, "Reported bird strike; damage status strictly preserved as UNKNOWN.", ["AIRFRAME"], ["damage_status=UNKNOWN", "bird_strike=True"], "MODERATE", INF, IMP, ["MONITOR_CONDITION", "REASSESS_AIRCRAFT_STATE"], legacy="BIRD_STRIKE_SIM", flags={"damage_status": "UNKNOWN", "bird_strike": True}, approval=False),
    _e("EXT-02", "Bird activity near aircraft", EXT, ConditionType.EXTERNAL_HAZARD, "Wildlife advisory in flight path.", ["ENVIRONMENT"], ["wildlife_activity=NEARBY"], "LOW", INF, PAR, ["MONITOR_CONDITION"], flags={"wildlife_activity": "NEARBY"}, approval=False),
    _e("EXT-03", "Suspected engine ingestion", EXT, ConditionType.EXTERNAL_HAZARD, "Suspected foreign object/bird ingestion into engine.", ["ENGINE"], ["damage_status=UNKNOWN", "ingestion_suspected=True"], "HIGH", ESC, CAT, ["ESCALATE_TO_SAFETY", "REQUEST_DIVERSION_ASSESSMENT"]),
    _e("EXT-04", "External object impact", EXT, ConditionType.EXTERNAL_HAZARD, "Unidentified external object strike.", ["AIRFRAME"], ["damage_status=UNKNOWN"], "HIGH", ESC, CAT, ["ESCALATE_TO_SAFETY"]),
    _e("EXT-05", "Suspected structural damage", EXT, ConditionType.EXTERNAL_HAZARD, "Suspected airframe damage; UNKNOWN until inspection.", ["AIRFRAME"], ["damage_status=UNKNOWN"], "CRITICAL", EMR, CAT, ["ESCALATE_TO_SAFETY", "REQUEST_DIVERSION_ASSESSMENT"]),
    _e("EXT-06", "Lightning strike report", EXT, ConditionType.EXTERNAL_HAZARD, "Lightning encounter reported; damage status UNKNOWN.", ["AIRFRAME", "ELECTRICAL"], ["damage_status=UNKNOWN", "lightning_strike=True"], "MODERATE", DEG, PAR, ["MONITOR_CONDITION", "REASSESS_AIRCRAFT_STATE"], flags={"damage_status": "UNKNOWN", "lightning_strike": True}),

    # --- Airport & Approach Conditions (6) ---
    _e("APT-01", "Destination runway unavailable", APT, ConditionType.AIRPORT_CONDITION, "Primary destination runway closed/unavailable.", ["AIRPORT"], ["dest_runway_available=False"], "HIGH", ESC, PAR, ["REASSESS_ROUTE", "REQUEST_DIVERSION_ASSESSMENT"], flags={"dest_runway_available": False}),
    _e("APT-02", "Destination runway condition deterioration", APT, ConditionType.AIRPORT_CONDITION, "Surface condition degraded (wet/contaminated).", ["AIRPORT"], ["dest_runway_condition=DEGRADED"], "MODERATE", DEG, CAT, ["REASSESS_ROUTE"]),
    _e("APT-03", "Approach navigation aid unavailable", APT, ConditionType.AIRPORT_CONDITION, "ILS/approach aid unavailable.", ["AIRPORT", "NAVAID"], ["approach_aid_available=False"], "MODERATE", DEG, CAT, ["REASSESS_ROUTE"]),
    _e("APT-04", "Airport weather deterioration", APT, ConditionType.AIRPORT_CONDITION, "Destination airport weather below planning criteria.", ["AIRPORT", "WEATHER"], ["dest_wx_degraded=True"], "MODERATE", DEG, PAR, ["REASSESS_WEATHER", "REASSESS_ROUTE"], flags={"dest_wx_degraded": True}),
    _e("APT-05", "Runway occupancy conflict", APT, ConditionType.AIRPORT_CONDITION, "Runway occupied during approach window.", ["AIRPORT"], ["runway_occupancy=CONFLICT"], "HIGH", ESC, CAT, ["HOLD_SIMULATED_TRAJECTORY"]),
    _e("APT-06", "Destination airport operational status unknown", APT, ConditionType.AIRPORT_CONDITION, "No authoritative status/NOTAM feed available.", ["AIRPORT"], ["dest_ops_status=UNKNOWN"], "LOW", INF, IMP, ["MONITOR_CONDITION"], flags={"dest_ops_status": "UNKNOWN"}, approval=False),
]

_INDEX: dict[str, ComprehensiveScenarioEntry] = {s.scenario_id: s for s in ALL_SCENARIOS}


def list_comprehensive_scenarios(
    *,
    category: str | None = None,
    classification: str | None = None,
    implementation_status: str | None = None,
    q: str | None = None,
) -> list[ComprehensiveScenarioEntry]:
    items = ALL_SCENARIOS
    if category:
        c = category.strip().upper()
        items = [s for s in items if s.category.value == c]
    if classification:
        cl = classification.strip().upper()
        items = [s for s in items if s.classification.value == cl]
    if implementation_status:
        st = implementation_status.strip().upper()
        items = [s for s in items if s.implementation_status.value == st]
    if q:
        term = q.strip().lower()
        items = [
            s
            for s in items
            if term in s.scenario_id.lower()
            or term in s.name.lower()
            or term in s.description.lower()
            or any(term in sys.lower() for sys in s.affected_systems)
        ]
    return items


def get_comprehensive_scenario(scenario_id: str) -> ComprehensiveScenarioEntry | None:
    return _INDEX.get((scenario_id or "").strip().upper())


def get_catalogue_statistics() -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_category: dict[str, int] = {}
    by_class: dict[str, int] = {}
    for s in ALL_SCENARIOS:
        by_status[s.implementation_status.value] = by_status.get(s.implementation_status.value, 0) + 1
        by_category[s.category.value] = by_category.get(s.category.value, 0) + 1
        by_class[s.classification.value] = by_class.get(s.classification.value, 0) + 1
    return {
        "total": len(ALL_SCENARIOS),
        "by_implementation_status": by_status,
        "by_category": by_category,
        "by_classification": by_class,
    }
