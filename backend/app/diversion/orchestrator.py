"""Event-triggered Phase 9 Diversion Orchestrator & Service."""

import logging
import threading
import uuid
from datetime import datetime, timezone

from app.database.airport_db_repository import AirportDBRepository
from app.diversion.candidate_finder import find_candidates
from app.diversion.models import (
    AircraftStateSnapshot,
    DiversionAnalysis,
    DiversionAnalysisStatus,
    DiversionDecisionRequest,
    DiversionStatusResponse,
    RankingWeights,
    TriggerPolicy,
)
from app.diversion.provenance import collect_provenance
from app.diversion.ranking import rank_candidates
from app.diversion.repository import DiversionRepository
from app.diversion.suitability import evaluate_candidate
from app.diversion.trigger import should_trigger_diversion
from app.models.monitoring import EventCategory, EventDataOrigin, MonitoringEvent
from app.models.safety import SafetyEvent
from app.weather.service import WeatherIntelligenceService

logger = logging.getLogger(__name__)


class DiversionService:
    """Thread-safe, strictly event-triggered diversion analysis orchestrator."""

    def __init__(
        self,
        repository: DiversionRepository | None = None,
        airport_repo: AirportDBRepository | None = None,
        weather_service: WeatherIntelligenceService | None = None,
        monitoring_repo=None,
        policy: TriggerPolicy | None = None,
        weights: RankingWeights | None = None,
        state_provider=None,
    ) -> None:
        self._lock = threading.Lock()
        self.repository = repository or DiversionRepository()
        self.airport_repo = airport_repo or AirportDBRepository()
        self.weather_service = weather_service
        self.monitoring_repo = monitoring_repo
        self.policy = policy or TriggerPolicy()
        self.weights = weights or RankingWeights()
        self.state_provider = state_provider

    def _emit_monitoring(
        self,
        title: str,
        description: str,
        analysis: DiversionAnalysis,
        severity: str = "INFO",
        event_type: EventCategory = EventCategory.SAFETY_ASSESSMENT,
    ) -> None:
        if self.monitoring_repo is None:
            return
        try:
            origin = (
                EventDataOrigin.REAL
                if analysis.data_origin == "REAL"
                else EventDataOrigin.SIMULATED
            )
            self.monitoring_repo.record_event(
                MonitoringEvent(
                    event_id=f"divmon-{uuid.uuid4().hex[:10]}",
                    event_type=event_type,
                    severity=severity,
                    source_module="diversion_engine",
                    aircraft_id=analysis.aircraft_id,
                    simulation_id=analysis.simulation_id,
                    title=title,
                    description=description,
                    event_timestamp=datetime.now(tz=timezone.utc),
                    metadata={"analysis_id": analysis.analysis_id, "status": analysis.status.value},
                    data_origin=origin,
                )
            )
        except Exception:
            logger.exception("Failed to emit monitoring event for %s", analysis.analysis_id)

    def _build_snapshot(self, event: SafetyEvent) -> AircraftStateSnapshot:
        if self.state_provider is not None:
            snap = self.state_provider(event.aircraft_id, event.simulation_id)
            if snap is not None:
                return snap
        return AircraftStateSnapshot(
            aircraft_id=event.aircraft_id,
            simulation_id=event.simulation_id,
            data_origin=event.source or "SIMULATED",
        )

    def _run_analysis(self, analysis: DiversionAnalysis) -> DiversionAnalysis:
        analysis.status = DiversionAnalysisStatus.ANALYZING
        analysis.updated_at = datetime.now(tz=timezone.utc)
        self.repository.save(analysis)

        try:
            raw_candidates = find_candidates(
                analysis.aircraft_snapshot,
                self.airport_repo,
                radius_nm=self.policy.search_radius_nm,
                max_candidates=self.policy.max_candidates,
            )
            evaluated = [
                evaluate_candidate(
                    c,
                    analysis.aircraft_snapshot,
                    reserve_minutes=self.policy.reserve_minutes,
                    weather_service=self.weather_service,
                )
                for c in raw_candidates
            ]
            ranked, rec_ident, rec_note = rank_candidates(evaluated, self.weights)

            used_fuel = any(c.fuel.status != "INSUFFICIENT_DATA" for c in ranked)
            prov = collect_provenance(
                analysis.data_origin,
                ranked,
                used_weather=self.weather_service is not None,
                used_fuel=used_fuel,
            )

            missing: list[str] = []
            if analysis.aircraft_snapshot.latitude is None or analysis.aircraft_snapshot.longitude is None:
                missing.append("aircraft_position")
            if not ranked:
                analysis.status = DiversionAnalysisStatus.INSUFFICIENT_DATA
            elif rec_ident is None:
                analysis.status = DiversionAnalysisStatus.INSUFFICIENT_DATA
            else:
                analysis.status = DiversionAnalysisStatus.READY_FOR_REVIEW

            analysis.candidates = ranked
            analysis.recommended_candidate_ident = rec_ident
            analysis.recommendation_note = rec_note
            analysis.provenance = prov
            analysis.missing_information = missing
            analysis.updated_at = datetime.now(tz=timezone.utc)
            self.repository.save(analysis)

            ev_title = (
                "DIVERSION_RECOMMENDATION_READY"
                if analysis.status == DiversionAnalysisStatus.READY_FOR_REVIEW
                else "DIVERSION_INSUFFICIENT_DATA"
            )
            self._emit_monitoring(
                ev_title,
                f"{analysis.aircraft_id}: {len(ranked)} candidate(s) evaluated. {rec_note}",
                analysis,
                severity=analysis.trigger_severity,
            )
            return analysis
        except Exception as exc:
            logger.exception("Diversion analysis failed for %s", analysis.analysis_id)
            analysis.status = DiversionAnalysisStatus.ANALYSIS_FAILED
            analysis.recommendation_note = f"Analysis failed: {type(exc).__name__}"
            analysis.updated_at = datetime.now(tz=timezone.utc)
            self.repository.save(analysis)
            return analysis

    def handle_safety_event(
        self,
        event: SafetyEvent,
        *,
        snapshot: AircraftStateSnapshot | None = None,
    ) -> DiversionAnalysis | None:
        """Strictly event-triggered entry point invoked by Safety Engine."""
        eligible, _reason = should_trigger_diversion(event, self.policy)
        if not eligible:
            return None

        with self._lock:
            existing = self.repository.get_by_event_id(event.event_id)
            if existing is not None:
                return existing  # idempotent: never duplicate for same event

            snap = snapshot or self._build_snapshot(event)
            sim_run_id = getattr(snap, "simulation_run_id", None)
            if sim_run_id is None and self.state_provider is not None and event.simulation_id:
                try:
                    from app.api.routes.simulations import manager as _sm
                    inst = _sm.get(event.simulation_id)
                    if inst is not None:
                        sim_run_id = inst.run_id
                except Exception:
                    pass
            analysis = DiversionAnalysis(
                analysis_id=f"diva-{uuid.uuid4().hex[:10]}",
                source_safety_event_id=event.event_id,
                aircraft_id=event.aircraft_id,
                simulation_id=event.simulation_id,
                simulation_run_id=sim_run_id,
                data_origin=event.source or snap.data_origin,
                trigger_category=event.event_type,
                trigger_severity=(
                    event.severity.value
                    if hasattr(event.severity, "value")
                    else str(event.severity)
                ),
                trigger_description=event.description,
                trigger_timestamp=event.timestamp,
                status=DiversionAnalysisStatus.TRIGGERED,
                aircraft_snapshot=snap,
            )
            self.repository.save(analysis)
            self.repository.record_history(
                analysis_id=analysis.analysis_id,
                previous_status="NONE",
                new_status="TRIGGERED",
                actor_id="safety_engine",
                reason=f"Triggered by {event.event_type} ({analysis.trigger_severity})",
            )
            self._emit_monitoring(
                "DIVERSION_ANALYSIS_TRIGGERED",
                f"Diversion analysis triggered for {analysis.aircraft_id} by {event.event_type}.",
                analysis,
                severity=analysis.trigger_severity,
            )
            return self._run_analysis(analysis)

    def reassess(
        self,
        analysis_id: str,
        *,
        snapshot: AircraftStateSnapshot | None = None,
        actor_id: str = "operator",
    ) -> DiversionAnalysis | None:
        with self._lock:
            analysis = self.repository.get(analysis_id)
            if analysis is None:
                return None
            prev = analysis.status.value
            if snapshot is not None:
                analysis.aircraft_snapshot = snapshot
            elif self.state_provider is not None:
                latest = self.state_provider(analysis.aircraft_id, analysis.simulation_id)
                if latest is not None:
                    analysis.aircraft_snapshot = latest
            analysis.reassessment_count += 1
            self.repository.record_history(
                analysis_id=analysis.analysis_id,
                previous_status=prev,
                new_status="ANALYZING",
                actor_id=actor_id,
                reason="Manual reassessment requested",
            )
            self._emit_monitoring(
                "DIVERSION_REASSESSMENT_STARTED",
                f"Reassessment #{analysis.reassessment_count} started for {analysis.aircraft_id}.",
                analysis,
            )
            return self._run_analysis(analysis)

    def apply_decision(
        self, analysis_id: str, req: DiversionDecisionRequest
    ) -> DiversionAnalysis | None:
        """Record mandatory dispatcher decision (never autonomously diverts aircraft)."""
        allowed = {"APPROVED", "REJECTED", "MODIFICATION_REQUESTED"}
        target = req.decision.strip().upper()
        if target not in allowed:
            raise ValueError(f"Unsupported decision '{req.decision}'. Allowed: {sorted(allowed)}")
        if target == "REJECTED" and not (req.reason or "").strip():
            raise ValueError("Rejection requires a reason.")
        if target == "MODIFICATION_REQUESTED" and not (req.notes or "").strip():
            raise ValueError("Modification request requires notes.")

        with self._lock:
            analysis = self.repository.get(analysis_id)
            if analysis is None:
                return None
            if (
                req.simulation_run_id
                and analysis.simulation_run_id
                and req.simulation_run_id != analysis.simulation_run_id
            ):
                raise ValueError(
                    f"Stale decision rejected: analysis belongs to run '{analysis.simulation_run_id}', "
                    f"not '{req.simulation_run_id}'."
                )
            prev = analysis.status.value
            new_status = DiversionAnalysisStatus(target)
            analysis.status = new_status
            analysis.decision_actor = req.actor_id
            analysis.decision_reason = req.reason
            analysis.decision_notes = req.notes
            analysis.selected_candidate_ident = (
                req.selected_candidate_ident or analysis.recommended_candidate_ident
            )
            analysis.updated_at = datetime.now(tz=timezone.utc)
            self.repository.save(analysis)
            self.repository.record_history(
                analysis_id=analysis.analysis_id,
                previous_status=prev,
                new_status=new_status.value,
                actor_id=req.actor_id,
                reason=req.reason,
                notes=req.notes,
                selected_candidate_ident=analysis.selected_candidate_ident,
            )
            self._emit_monitoring(
                f"DIVERSION_{new_status.value}",
                f"Dispatcher {req.actor_id} marked diversion analysis {new_status.value}"
                + (f" ({analysis.selected_candidate_ident})" if analysis.selected_candidate_ident else ""),
                analysis,
            )
            return analysis

    def status_summary(self) -> DiversionStatusResponse:
        all_items = self.repository.list_analyses(limit=200)
        active = sum(
            1
            for a in all_items
            if a.status in (DiversionAnalysisStatus.TRIGGERED, DiversionAnalysisStatus.ANALYZING)
        )
        ready = sum(
            1 for a in all_items if a.status == DiversionAnalysisStatus.READY_FOR_REVIEW
        )
        return DiversionStatusResponse(
            total_analyses=len(all_items),
            active_analyses=active,
            ready_for_review=ready,
            trigger_policy=self.policy,
            ranking_weights=self.weights,
        )
