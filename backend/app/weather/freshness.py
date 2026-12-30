"""Data freshness evaluation for aviation weather observations and forecasts."""

from datetime import datetime, timezone

from app.weather.models import FreshnessStatus, WeatherFreshness, WeatherThresholds


def evaluate_observation_freshness(
    observation_time: datetime | None,
    *,
    now: datetime | None = None,
    thresholds: WeatherThresholds | None = None,
) -> WeatherFreshness:
    ref_now = now or datetime.now(tz=timezone.utc)
    cfg = thresholds or WeatherThresholds()
    if observation_time is None:
        return WeatherFreshness(
            status=FreshnessStatus.UNAVAILABLE,
            age_seconds=None,
            evaluated_at=ref_now,
            reason="Observation timestamp missing.",
        )
    obs = (
        observation_time
        if observation_time.tzinfo
        else observation_time.replace(tzinfo=timezone.utc)
    )
    age = max(0.0, (ref_now - obs).total_seconds())
    if age <= cfg.metar_fresh_seconds:
        return WeatherFreshness(
            status=FreshnessStatus.FRESH,
            age_seconds=round(age, 1),
            evaluated_at=ref_now,
            reason=f"Observed {int(age // 60)}m ago.",
        )
    if age <= cfg.metar_stale_seconds:
        return WeatherFreshness(
            status=FreshnessStatus.AGING,
            age_seconds=round(age, 1),
            evaluated_at=ref_now,
            reason=f"Observed {int(age // 60)}m ago (aging).",
        )
    return WeatherFreshness(
        status=FreshnessStatus.STALE,
        age_seconds=round(age, 1),
        evaluated_at=ref_now,
        reason=f"Observed {int(age // 60)}m ago (exceeds {int(cfg.metar_stale_seconds // 60)}m threshold).",
    )


def evaluate_forecast_freshness(
    valid_from: datetime | None,
    valid_to: datetime | None,
    *,
    now: datetime | None = None,
) -> WeatherFreshness:
    ref_now = now or datetime.now(tz=timezone.utc)
    if valid_to is None:
        return WeatherFreshness(
            status=FreshnessStatus.UNAVAILABLE,
            evaluated_at=ref_now,
            reason="Forecast validity period missing.",
        )
    v_to = valid_to if valid_to.tzinfo else valid_to.replace(tzinfo=timezone.utc)
    if ref_now > v_to:
        age = (ref_now - v_to).total_seconds()
        return WeatherFreshness(
            status=FreshnessStatus.STALE,
            age_seconds=round(age, 1),
            evaluated_at=ref_now,
            reason="TAF validity period has expired.",
        )
    if valid_from is not None:
        v_from = valid_from if valid_from.tzinfo else valid_from.replace(tzinfo=timezone.utc)
        age = max(0.0, (ref_now - v_from).total_seconds())
        return WeatherFreshness(
            status=FreshnessStatus.FRESH,
            age_seconds=round(age, 1),
            evaluated_at=ref_now,
            reason="TAF within active validity period.",
        )
    return WeatherFreshness(
        status=FreshnessStatus.FRESH,
        evaluated_at=ref_now,
        reason="TAF valid.",
    )
