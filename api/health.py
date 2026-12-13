"""Pure helpers for the pipeline health page."""
from __future__ import annotations

from datetime import datetime, timedelta

# A run still marked "running" after this long was killed (window closed, PC slept...).
STALE_AFTER = timedelta(hours=3)

STATUS_LABELS = {
    "success": "✅ Success",
    "failed": "❌ Failed",
    "running": "⏳ Running",
    "interrupted": "⚠️ Interrupted",
}


def run_state(status: str, started_at: datetime, finished_at: datetime | None, now: datetime) -> str:
    """Normalize a pipeline_runs row into success / failed / running / interrupted."""
    if status == "running" and finished_at is None and now - started_at > STALE_AFTER:
        return "interrupted"
    return status if status in STATUS_LABELS else "failed"


def duration_minutes(started_at: datetime, finished_at: datetime | None) -> float | None:
    if finished_at is None:
        return None
    return round((finished_at - started_at).total_seconds() / 60, 1)
