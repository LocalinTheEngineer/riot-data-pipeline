from datetime import datetime, timedelta, timezone

from dashboard.health import duration_minutes, run_state

NOW = datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc)


def test_recent_running_run_is_running():
    assert run_state("running", NOW - timedelta(minutes=20), None, NOW) == "running"


def test_old_unfinished_run_is_interrupted():
    assert run_state("running", NOW - timedelta(hours=5), None, NOW) == "interrupted"


def test_success_and_failed_pass_through():
    start = NOW - timedelta(hours=10)
    assert run_state("success", start, start + timedelta(minutes=30), NOW) == "success"
    assert run_state("failed", start, start + timedelta(minutes=1), NOW) == "failed"


def test_duration():
    start = NOW - timedelta(minutes=90)
    assert duration_minutes(start, start + timedelta(minutes=37, seconds=30)) == 37.5
    assert duration_minutes(start, None) is None
