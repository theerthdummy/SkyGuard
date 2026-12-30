"""Event-triggered eligibility gate for Phase 9 Diversion Engine."""

from app.diversion.models import TriggerPolicy
from app.models.safety import SafetyEvent

SEVERITY_RANK = {
    "INFO": 0,
    "LOW": 1,
    "MODERATE": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


def should_trigger_diversion(
    event: SafetyEvent,
    policy: TriggerPolicy | None = None,
) -> tuple[bool, str]:
    """Return (eligible, reason) for a Safety Engine event.

    LOW / INFO alerts, resolved alerts, and ineligible categories never trigger
    diversion analysis.
    """
    cfg = policy or TriggerPolicy()
    cat = (event.event_type or "").upper()
    sev = event.severity.value if hasattr(event.severity, "value") else str(event.severity).upper()
    stat = event.status.value if hasattr(event.status, "value") else str(event.status).upper()

    if stat not in cfg.eligible_statuses:
        return False, f"Alert status '{stat}' is not eligible for diversion analysis."
    if cat not in cfg.eligible_categories:
        return False, f"Alert category '{cat}' is not in configured trigger policy."
    if SEVERITY_RANK.get(sev, 0) < SEVERITY_RANK.get(cfg.minimum_severity.upper(), 3):
        return False, f"Alert severity '{sev}' is below minimum '{cfg.minimum_severity}'."
    return True, f"Qualifying {sev} {cat} alert."
