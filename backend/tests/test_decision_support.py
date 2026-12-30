"""Unit tests for Phase 4 AI-Assisted Flight Decision Support."""

from fastapi.testclient import TestClient

from app.agents.decision_support.models import (
    DecisionContext,
    RecommendationCategory,
    RecommendationStatus,
)
from app.agents.decision_support.providers.base import DecisionSupportProvider
from app.agents.decision_support.service import DecisionSupportService
from app.main import app

client = TestClient(app)


class FailingProvider(DecisionSupportProvider):
    @property
    def name(self) -> str:
        return "failing_llm"

    def generate(self, context: DecisionContext):
        raise TimeoutError("Simulated LLM timeout")


class MalformedProvider(DecisionSupportProvider):
    @property
    def name(self) -> str:
        return "malformed_llm"

    def generate(self, context: DecisionContext):
        return {"invalid": "not a list of Recommendations"}


def test_provider_timeout_and_malformed_output_fallback() -> None:
    ctx = DecisionContext(aircraft_id="SG302", data_source="SIMULATED")
    for bad in (FailingProvider(), MalformedProvider()):
        svc = DecisionSupportService(primary_provider=bad)
        recs = svc.assess(ctx)
        assert len(recs) == 1
        assert recs[0].category == RecommendationCategory.NO_ACTION_REQUIRED
        assert recs[0].provider_used == "deterministic_local"


def test_all_recommendation_scenarios() -> None:
    svc = DecisionSupportService()

    # Fuel shortfall with diversion candidate
    fuel_ctx = DecisionContext(
        aircraft_id="FUEL1",
        data_source="SIMULATED",
        fuel_remaining_kg=1400,
        fuel_capacity_kg=19000,
        fuel_percentage=7.4,
        reserve_fuel_kg=1800,
        estimated_fuel_at_destination_kg=400,
        triggered_safety_rules=[{"rule_id": "FUEL_CRITICAL", "reason": "Critical fuel"}],
        nearby_diversion_candidates=[
            {"ident": "VOBL", "name": "Kempegowda International", "distance_nm": 120.5}
        ],
    )
    fuel_recs = svc.assess(fuel_ctx)
    assert any(r.category == RecommendationCategory.DIVERSION_CONSIDERATION for r in fuel_recs)
    assert any(r.highlight_airport_ident == "VOBL" for r in fuel_recs)

    # Weather METAR vs TAF distinction
    wx_ctx = DecisionContext(
        aircraft_id="WX1",
        data_source="SIMULATED",
        weather_observations=[{"station_id": "VOHS", "metar": "VOHS 251500Z 27012KT 3000 TSRA"}],
        weather_forecasts=[{"station_id": "VIDP", "raw_taf": "TAF VIDP 251200Z 2512/2618 FG"}],
    )
    wx_recs = svc.assess(wx_ctx)
    wx_titles = [r.title for r in wx_recs]
    assert any("METAR" in t for t in wx_titles)
    assert any("TAF" in t for t in wx_titles)

    # Traffic conflict advisory
    tr_ctx = DecisionContext(
        aircraft_id="TR1",
        data_source="SIMULATED",
        triggered_safety_rules=[{"rule_id": "CONFLICT_ADVISORY", "reason": "3 NM separation"}],
    )
    tr_recs = svc.assess(tr_ctx)
    assert any(r.category == RecommendationCategory.TRAFFIC_AWARENESS for r in tr_recs)

    # Missing/stale data warning
    dq_ctx = DecisionContext(
        aircraft_id="REAL1",
        data_source="REAL",
        missing_information=["fuel_remaining_kg"],
        triggered_safety_rules=[{"rule_id": "DATA_STALE", "reason": "Stale"}],
    )
    dq_recs = svc.assess(dq_ctx)
    assert any(r.category == RecommendationCategory.DATA_QUALITY_WARNING for r in dq_recs)


def test_decision_support_api_endpoints() -> None:
    res = client.post(
        "/api/decision-support/assess/SG302",
        json={"route_distance_nm": 1600.0, "reserve_minutes": 45},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total"] >= 1
    rec_id = body["items"][0]["recommendation_id"]

    # Retrieve & filter
    assert client.get(f"/api/decision-support/recommendations/{rec_id}").status_code == 200
    lst = client.get("/api/decision-support/recommendations?aircraft_id=SG302")
    assert lst.status_code == 200
    assert lst.json()["total"] >= 1

    # Acknowledge status update
    upd = client.patch(
        f"/api/decision-support/recommendations/{rec_id}/status",
        json={"status": RecommendationStatus.ACKNOWLEDGED.value},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "ACKNOWLEDGED"

    # Aircraft summary
    summary = client.get("/api/decision-support/aircraft/SG302/summary")
    assert summary.status_code == 200
    assert summary.json()["aircraft_id"] == "SG302"
