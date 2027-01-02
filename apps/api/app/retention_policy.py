"""Opt-in, environment-configured retention deadlines for uploaded binaries."""
import os
from datetime import datetime, timedelta, timezone


class RetentionConfigurationError(ValueError):
    pass


def retention_deadline(env_name: str, *, now: datetime | None = None) -> datetime | None:
    """Return an expiry timestamp when configured; otherwise preserve the file indefinitely."""
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return None
    try:
        days = int(raw)
    except ValueError as exc:
        raise RetentionConfigurationError(f"{env_name} must be a whole number of days") from exc
    if days < 1 or days > 36500:
        raise RetentionConfigurationError(f"{env_name} must be between 1 and 36500 days")
    anchor = now or datetime.now(timezone.utc)
    if anchor.tzinfo is None:
        raise RetentionConfigurationError("Retention calculation requires a timezone-aware timestamp")
    return anchor + timedelta(days=days)
