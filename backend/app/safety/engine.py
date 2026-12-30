"""Modular, deterministic Phase 3 Aviation Safety Intelligence Engine.

Every risk score is traceable to explicit configurable rules and evidence.
Missing data is reported as missing — never interpreted as proof of safety.
"""

import threading
import uuid
from datetime import datetime, timezone

from app.aviation.fuel_engine import (
    compute_endurance_seconds,
    compute_fuel_consumed,
    compute_fuel_percentage,
)
from app.aviation.geo import great_circle_distance_nm
from app.models.safety import (
    RiskLevel,
    SafetyAssessment,
    SafetyEvent,
    SafetyEventStatus,
    SafetyRuleInfo,
    TriggeredRule,
)

# Configurable educational rule definitions
SAFETY_RULES: list[SafetyRuleInfo] = [
    SafetyRuleInfo(
        rule_id="FUEL_CRITICAL",
        category="FUEL",
        description="Fuel remaining below 10% or endurance under 30 minutes.",
        severity=RiskLevel.CRITICAL,
        weight=60,
        threshold_notes="pct < 10% or endurance < 30 min",
    ),
    SafetyRuleInfo(
        rule_id="FUEL_LOW",
        category="FUEL",
        description="Fuel remaining below 20% or endurance under 60 minutes.",
        severity=RiskLevel.HIGH,
        weight=35,
        threshold_notes="pct < 20% or endurance < 60 min",
    ),
    SafetyRuleInfo(
        rule_id="FUEL_CAUTION",
        category="FUEL",
        description="Fuel remaining below 35% or endurance under 120 minutes.",
        severity=RiskLevel.MODERATE,
        weight=15,
        threshold_notes="pct < 35% or endurance < 120 min",
    ),
    SafetyRuleInfo(
        rule_id="FUEL_INSUFFICIENT_ROUTE",
        category="ROUTE",
        description="Estimated remaining fuel at destination falls below reserve.",
        severity=RiskLevel.HIGH,
        weight=40,
        threshold_notes="fuel_at_dest < reserve_fuel (default 45 min)",
    ),
    SafetyRuleInfo(
        rule_id="FUEL_MISSING",
        category="DATA_QUALITY",
        description="Fuel remaining or capacity data is unavailable.",
        severity=RiskLevel.LOW,
        weight=10,
        threshold_notes="fuel_remaining_kg is null",
    ),
    SafetyRuleInfo(
        rule_id="POSITION_MISSING",
        category="STATE",
        description="Aircraft latitude or longitude is unavailable.",
        severity=RiskLevel.MODERATE,
        weight=25,
        threshold_notes="latitude or longitude is null",
    ),
    SafetyRuleInfo(
        rule_id="DATA_STALE",
        category="DATA_QUALITY",
        description="Observation timestamp is older than freshness threshold.",
        severity=RiskLevel.MODERATE,
        weight=20,
        threshold_notes="age > 120 seconds",
    ),
    SafetyRuleInfo(
        rule_id="SPEED_ANOMALY",
        category="STATE",
        description="Airborne groundspeed unusually high (> 620 kt) or low (< 80 kt in cruise).",
        severity=RiskLevel.MODERATE,
        weight=20,
        threshold_notes="cruise gs < 80 kt or > 620 kt",
    ),
    SafetyRuleInfo(
        rule_id="CONFLICT_ADVISORY",
        category="SEPARATION",
        description="Potential horizontal/vertical proximity with another aircraft (educational advisory).",
        severity=RiskLevel.HIGH,
        weight=45,
        threshold_notes="horizontal < 5 NM and vertical < 1000 ft",
    ),
    SafetyRuleInfo(
        rule_id="ROUTE_MISSING",
        category="ROUTE",
        description="No origin/destination route information assigned.",
        severity=RiskLevel.INFO,
        weight=5,
        threshold_notes="origin_icao or destination_icao missing",
    ),
]


def score_to_risk_level(score: int) -> RiskLevel:
    if score >= 75:
        return RiskLevel.CRITICAL
    if score >= 50:
        return RiskLevel.HIGH
    if score >= 25:
        return RiskLevel.MODERATE
    if score >= 10:
        return RiskLevel.LOW
    return RiskLevel.INFO


class SafetyEngine:
    """Rule-based, explainable safety assessment & event manager."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._assessments: dict[str, SafetyAssessment] = {}
        self._events: dict[str, SafetyEvent] = {}
        # Deduplication key -> active event_id
        self._active_dedup: dict[tuple[str, str], str] = {}
        self.on_event_created = None

    def list_rules(self) -> list[SafetyRuleInfo]:
        return list(SAFETY_RULES)

    def _record_event(
        self,
        aircraft_id: str,
        simulation_id: str | None,
        rule: TriggeredRule,
        source: str,
    ) -> None:
        dedup_key = (aircraft_id, rule.rule_id)
        with self._lock:
            existing_id = self._active_dedup.get(dedup_key)
            if existing_id and existing_id in self._events:
                existing = self._events[existing_id]
                if existing.status != SafetyEventStatus.RESOLVED:
                    # Do not duplicate an unchanged open/acknowledged event
                    return

            event_id = f"sev-{uuid.uuid4().hex[:10]}"
            new_event = SafetyEvent(
                event_id=event_id,
                aircraft_id=aircraft_id,
                simulation_id=simulation_id,
                event_type=rule.rule_id,
                severity=rule.severity,
                description=rule.reason,
                contributing_factors=[f"{rule.category}: {rule.reason}"],
                timestamp=datetime.now(tz=timezone.utc),
                source=source,
                status=SafetyEventStatus.OPEN,
            )
            self._events[event_id] = new_event
            self._active_dedup[dedup_key] = event_id
        if self.on_event_created is not None:
            try:
                self.on_event_created(new_event)
            except Exception:
                pass

    def evaluate_aircraft(
        self,
        *,
        aircraft_id: str,
        source: str,
        latitude: float | None,
        longitude: float | None,
        altitude_ft: float | None,
        groundspeed_kts: float | None,
        flight_phase: str | None,
        origin_icao: str | None,
        destination_icao: str | None,
        fuel_capacity_kg: float | None,
        fuel_remaining_kg: float | None,
        fuel_flow_kg_per_hour: float | None,
        observation_age_seconds: float | None = None,
        simulation_id: str | None = None,
        route_distance_nm: float | None = None,
        reserve_minutes: float = 45.0,
        other_aircraft: list[dict] | None = None,
    ) -> SafetyAssessment:
        triggered: list[TriggeredRule] = []
        missing: list[str] = []
        sources: list[str] = [source]

        # 1. Position check
        if latitude is None or longitude is None:
            missing.append("position (latitude/longitude)")
            triggered.append(
                TriggeredRule(
                    rule_id="POSITION_MISSING",
                    category="STATE",
                    severity=RiskLevel.MODERATE,
                    score_contribution=25,
                    reason="Aircraft position coordinates are unavailable.",
                )
            )

        # 2. Freshness check
        if observation_age_seconds is not None and observation_age_seconds > 120:
            triggered.append(
                TriggeredRule(
                    rule_id="DATA_STALE",
                    category="DATA_QUALITY",
                    severity=RiskLevel.MODERATE,
                    score_contribution=20,
                    reason=f"Observation is stale ({round(observation_age_seconds)}s old > 120s).",
                    evidence={"age_seconds": round(observation_age_seconds, 1)},
                )
            )

        # 3. Route check
        if not origin_icao or not destination_icao:
            missing.append("route (origin/destination ICAO)")
            triggered.append(
                TriggeredRule(
                    rule_id="ROUTE_MISSING",
                    category="ROUTE",
                    severity=RiskLevel.INFO,
                    score_contribution=5,
                    reason="No complete origin/destination route assigned.",
                )
            )

        # 4. Speed check (cruise phase)
        if groundspeed_kts is None:
            missing.append("groundspeed_kts")
        elif flight_phase == "CRUISE" and (groundspeed_kts < 80 or groundspeed_kts > 620):
            triggered.append(
                TriggeredRule(
                    rule_id="SPEED_ANOMALY",
                    category="STATE",
                    severity=RiskLevel.MODERATE,
                    score_contribution=20,
                    reason=f"Unusual cruise groundspeed: {groundspeed_kts} kt.",
                    evidence={"groundspeed_kts": groundspeed_kts},
                )
            )

        # 5. Fuel checks
        if fuel_remaining_kg is None:
            missing.append("fuel_remaining_kg")
            triggered.append(
                TriggeredRule(
                    rule_id="FUEL_MISSING",
                    category="DATA_QUALITY",
                    severity=RiskLevel.LOW,
                    score_contribution=10,
                    reason="Fuel remaining is unavailable (cannot confirm fuel safety).",
                )
            )
        else:
            pct = (
                compute_fuel_percentage(fuel_remaining_kg, fuel_capacity_kg)
                if fuel_capacity_kg and fuel_remaining_kg <= fuel_capacity_kg
                else None
            )
            endurance_s = compute_endurance_seconds(
                fuel_remaining_kg, fuel_flow_kg_per_hour
            )
            end_min = endurance_s / 60.0 if endurance_s is not None else None

            if (pct is not None and pct < 10) or (end_min is not None and end_min < 30):
                triggered.append(
                    TriggeredRule(
                        rule_id="FUEL_CRITICAL",
                        category="FUEL",
                        severity=RiskLevel.CRITICAL,
                        score_contribution=60,
                        reason=f"Critical fuel state (pct={pct}%, endurance={round(end_min, 1) if end_min is not None else '--'} min).",
                        evidence={"fuel_percentage": pct, "endurance_min": end_min},
                    )
                )
            elif (pct is not None and pct < 20) or (end_min is not None and end_min < 60):
                triggered.append(
                    TriggeredRule(
                        rule_id="FUEL_LOW",
                        category="FUEL",
                        severity=RiskLevel.HIGH,
                        score_contribution=35,
                        reason=f"Low fuel state (pct={pct}%, endurance={round(end_min, 1) if end_min is not None else '--'} min).",
                        evidence={"fuel_percentage": pct, "endurance_min": end_min},
                    )
                )
            elif (pct is not None and pct < 35) or (end_min is not None and end_min < 120):
                triggered.append(
                    TriggeredRule(
                        rule_id="FUEL_CAUTION",
                        category="FUEL",
                        severity=RiskLevel.MODERATE,
                        score_contribution=15,
                        reason=f"Elevated fuel caution (pct={pct}%, endurance={round(end_min, 1) if end_min is not None else '--'} min).",
                        evidence={"fuel_percentage": pct, "endurance_min": end_min},
                    )
                )

            if route_distance_nm and groundspeed_kts and groundspeed_kts > 0 and fuel_flow_kg_per_hour:
                dur_s = (route_distance_nm / groundspeed_kts) * 3600.0
                trip_fuel = compute_fuel_consumed(fuel_flow_kg_per_hour, dur_s) or 0.0
                reserve = fuel_flow_kg_per_hour * (reserve_minutes / 60.0)
                rem_dest = fuel_remaining_kg - trip_fuel
                if rem_dest < reserve:
                    triggered.append(
                        TriggeredRule(
                            rule_id="FUEL_INSUFFICIENT_ROUTE",
                            category="ROUTE",
                            severity=RiskLevel.HIGH,
                            score_contribution=40,
                            reason=(
                                f"Estimated fuel at destination ({round(rem_dest)} kg) "
                                f"is below {int(reserve_minutes)}m reserve ({round(reserve)} kg)."
                            ),
                            evidence={
                                "fuel_at_destination_kg": round(rem_dest, 1),
                                "reserve_fuel_kg": round(reserve, 1),
                            },
                        )
                    )

        # 6. Educational separation / conflict advisory
        if (
            other_aircraft
            and latitude is not None
            and longitude is not None
            and altitude_ft is not None
        ):
            for other in other_aircraft:
                o_lat = other.get("latitude")
                o_lon = other.get("longitude")
                o_alt = other.get("altitude_ft")
                o_id = other.get("aircraft_id", "unknown")
                if o_id == aircraft_id or o_lat is None or o_lon is None or o_alt is None:
                    continue
                h_nm = great_circle_distance_nm(latitude, longitude, o_lat, o_lon)
                v_ft = abs(altitude_ft - o_alt)
                if h_nm < 5.0 and v_ft < 1000.0:
                    triggered.append(
                        TriggeredRule(
                            rule_id="CONFLICT_ADVISORY",
                            category="SEPARATION",
                            severity=RiskLevel.HIGH,
                            score_contribution=45,
                            reason=(
                                f"Educational proximity advisory with {o_id}: "
                                f"{round(h_nm, 2)} NM horizontal, {round(v_ft)} ft vertical."
                            ),
                            evidence={
                                "other_aircraft_id": o_id,
                                "horizontal_nm": round(h_nm, 2),
                                "vertical_ft": round(v_ft, 1),
                            },
                        )
                    )

        score = min(100, sum(r.score_contribution for r in triggered))
        level = score_to_risk_level(score)

        # Emit deduplicated safety events for MODERATE+ rules
        for rule in triggered:
            if rule.severity in (RiskLevel.MODERATE, RiskLevel.HIGH, RiskLevel.CRITICAL):
                self._record_event(aircraft_id, simulation_id, rule, source)

        assessment = SafetyAssessment(
            assessment_id=f"sa-{uuid.uuid4().hex[:10]}",
            aircraft_id=aircraft_id,
            simulation_id=simulation_id,
            overall_risk_level=level,
            risk_score=score,
            contributing_factors=[r.reason for r in triggered],
            triggered_rules=triggered,
            missing_information=missing,
            data_sources=sources,
            assessment_timestamp=datetime.now(tz=timezone.utc),
        )
        with self._lock:
            self._assessments[aircraft_id] = assessment
        return assessment

    def get_latest_assessment(self, aircraft_id: str) -> SafetyAssessment | None:
        with self._lock:
            return self._assessments.get(aircraft_id)

    def list_events(
        self,
        aircraft_id: str | None = None,
        status: SafetyEventStatus | None = None,
    ) -> list[SafetyEvent]:
        with self._lock:
            items = list(self._events.values())
        if aircraft_id:
            items = [e for e in items if e.aircraft_id == aircraft_id]
        if status:
            items = [e for e in items if e.status == status]
        items.sort(key=lambda e: e.timestamp, reverse=True)
        return items

    def get_event(self, event_id: str) -> SafetyEvent | None:
        with self._lock:
            return self._events.get(event_id)

    def record_weather_findings(
        self,
        aircraft_id: str,
        simulation_id: str | None,
        findings: list,
        source: str = "aviationweather.gov",
    ) -> int:
        """Record deduplicated Phase 8 weather hazard findings as safety events."""
        recorded = 0
        for f in findings:
            try:
                sev = RiskLevel(f.severity.value if hasattr(f.severity, "value") else str(f.severity))
            except ValueError:
                sev = RiskLevel.MODERATE
            rule = TriggeredRule(
                rule_id=f.hazard_type.value if hasattr(f.hazard_type, "value") else str(f.hazard_type),
                category="WEATHER",
                severity=sev,
                score_contribution=35 if sev in (RiskLevel.HIGH, RiskLevel.CRITICAL) else 20,
                reason=f.explanation,
                evidence={
                    "finding_id": f.finding_id,
                    "affected_segment": f.affected_segment,
                    "source": f.source,
                    "data_freshness": (
                        f.data_freshness.value
                        if hasattr(f.data_freshness, "value")
                        else str(f.data_freshness)
                    ),
                },
            )
            self._record_event(aircraft_id, simulation_id, rule, source)
            recorded += 1
        return recorded

    def update_event_status(
        self, event_id: str, new_status: SafetyEventStatus
    ) -> SafetyEvent | None:
        with self._lock:
            ev = self._events.get(event_id)
            if ev is None:
                return None
            updated = ev.model_copy(update={"status": new_status})
            self._events[event_id] = updated
            return updated
