"""Deterministic ranking engine honoring hard fuel/runway constraints."""

from app.diversion.models import (
    CandidateEvaluation,
    RankingWeights,
    SuitabilityClassification,
)

SUITABILITY_TIER = {
    SuitabilityClassification.SUITABLE_WITH_AVAILABLE_DATA: 3,
    SuitabilityClassification.CONDITIONALLY_SUITABLE: 2,
    SuitabilityClassification.INSUFFICIENT_DATA: 1,
    SuitabilityClassification.UNSUITABLE: 0,
}


def rank_candidates(
    candidates: list[CandidateEvaluation],
    weights: RankingWeights | None = None,
) -> tuple[list[CandidateEvaluation], str | None, str]:
    """Rank candidates deterministically; never forces a winner without evidence."""
    if not candidates:
        return [], None, "No usable diversion candidates found within search radius."

    w = weights or RankingWeights()
    scored: list[CandidateEvaluation] = []
    for c in candidates:
        dims = c.dimension_scores
        weighted_sum = 0.0
        total_w = 0.0
        for key, weight in [
            ("fuel_feasibility", w.fuel_feasibility),
            ("weather", w.weather),
            ("runway", w.runway),
            ("distance", w.distance),
            ("data_completeness", w.data_completeness),
        ]:
            val = dims.get(key)
            if val is not None:
                weighted_sum += val * weight
                total_w += weight
        agg = round((weighted_sum / total_w) * 100.0, 1) if total_w > 0 else None
        scored.append(c.model_copy(update={"aggregate_score": agg}))

    # Hard constraint ordering: suitability tier strictly dominates aggregate score.
    scored.sort(
        key=lambda c: (
            SUITABILITY_TIER[c.suitability],
            c.aggregate_score if c.aggregate_score is not None else -1.0,
            -c.distance_nm,
        ),
        reverse=True,
    )

    ranked = [c.model_copy(update={"rank": i + 1}) for i, c in enumerate(scored)]
    top = ranked[0]

    if top.suitability in (
        SuitabilityClassification.SUITABLE_WITH_AVAILABLE_DATA,
        SuitabilityClassification.CONDITIONALLY_SUITABLE,
    ):
        note = (
            f"Top candidate {top.ident} ({top.suitability.value}) — "
            f"{top.distance_nm} NM away. Score is a deterministic heuristic, "
            "not a probability of safe landing. Dispatcher approval required."
        )
        return ranked, top.ident, note

    return (
        ranked,
        None,
        "Insufficient evidence or no feasible candidate meets hard constraints. No airport recommended.",
    )
