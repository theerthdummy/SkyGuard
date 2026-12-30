"""Structured explanation builder for Phase 4 recommendations."""

from app.agents.decision_support.models import ExplanationDetail


def build_explanation(
    *,
    what_was_detected: str,
    why_it_matters: str,
    supporting_observations: list[str],
    source_timestamps: list[str],
    confidence_or_uncertainty: str,
    suggested_next_step: str,
    limitations_and_assumptions: str = (
        "Advisory educational assessment based on available reference/simulated data. "
        "Does not constitute certified ATC, dispatch, or pilot-in-command guidance."
    ),
) -> ExplanationDetail:
    return ExplanationDetail(
        what_was_detected=what_was_detected,
        why_it_matters=why_it_matters,
        supporting_observations=supporting_observations,
        source_timestamps=source_timestamps,
        confidence_or_uncertainty=confidence_or_uncertainty,
        suggested_next_step=suggested_next_step,
        limitations_and_assumptions=limitations_and_assumptions,
    )
