"""Tests for the watchdog (step 14) and weekly digest (step 15)."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from bridge.status_publisher import IST
from dume.inspector import InspectionResult
from dume.run_patrol import check_limits
from dume.watchdog import check_heartbeat, main as watchdog_main, patrol_due
from dume.weekly_digest import prune_old_files, update_weekly_health

NOW = datetime(2026, 12, 8, 18, 0, tzinfo=IST)


def _status(path: Path, last_run: datetime) -> Path:
    path.write_text(json.dumps({"dume_heartbeat": {"last_run_at": last_run.isoformat()}}))
    return path


def test_watchdog_ok_when_recent_and_alerts_when_stale(tmp_path: Path) -> None:
    status = tmp_path / "latest_status.json"
    assert check_heartbeat(_status(status, NOW - timedelta(hours=4)), now=NOW)[0] is True
    ok, message = check_heartbeat(_status(status, NOW - timedelta(hours=5)), now=NOW)
    assert ok is False and "stalled" in message


def test_watchdog_alerts_when_status_missing(tmp_path: Path) -> None:
    assert check_heartbeat(tmp_path / "nope.json", now=NOW)[0] is False


def test_patrol_due_after_three_and_a_half_hours_or_no_status(tmp_path: Path) -> None:
    status = tmp_path / "latest_status.json"
    assert patrol_due(_status(status, NOW - timedelta(hours=3)), now=NOW) is False
    assert patrol_due(_status(status, NOW - timedelta(hours=3.5)), now=NOW) is True
    assert patrol_due(tmp_path / "nope.json", now=NOW) is True


def test_watchdog_writes_due_flag_for_the_workflow(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr("sys.argv", ["watchdog", str(tmp_path / "nope.json")])
    assert watchdog_main() == 1
    assert out.read_text() == "due=true\n"


def _log(root: Path, runs: list[tuple[datetime, bool]]) -> None:
    (root / "logs").mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps({"run_at": when.isoformat(), "checks": {"a": {"ok": ok}, "b": {"ok": True}}})
        for when, ok in runs
    ]
    (root / "logs" / "dume_runs.jsonl").write_text("\n".join(lines) + "\n")


def test_weekly_score_this_week_and_last_week(tmp_path: Path) -> None:
    _log(tmp_path, [
        (NOW - timedelta(days=1), True),
        (NOW - timedelta(days=2), False),   # this week: 3 of 4 checks passed
        (NOW - timedelta(days=9), True),    # last week: 2 of 2
    ])
    health = update_weekly_health(tmp_path, NOW)
    assert health["weekly_reliability_pct"] == 75.0
    assert health["last_week_reliability_pct"] == 100.0
    saved = json.loads((tmp_path / "updates" / "weekly_health.json").read_text())
    assert saved["weekly_reliability_pct"] == 75.0


def test_no_runs_gives_no_score(tmp_path: Path) -> None:
    assert update_weekly_health(tmp_path, NOW)["weekly_reliability_pct"] is None


def test_prune_drops_only_old_log_lines_and_reports(tmp_path: Path) -> None:
    _log(tmp_path, [(NOW - timedelta(days=40), True), (NOW - timedelta(days=2), True)])
    reports = tmp_path / "reports" / "dume"
    reports.mkdir(parents=True)
    (reports / "2026-10-01_0817.md").write_text("old")
    (reports / "2026-12-07_0817.md").write_text("new")
    (reports / ".gitkeep").write_text("")

    assert prune_old_files(tmp_path, NOW, keep_days=30) == 2
    assert len((tmp_path / "logs" / "dume_runs.jsonl").read_text().splitlines()) == 1
    assert sorted(p.name for p in reports.iterdir()) == [".gitkeep", "2026-12-07_0817.md"]


def test_limits_check_warns_before_a_key_expires(tmp_path: Path) -> None:
    (tmp_path / "bridge").mkdir()
    (tmp_path / "bridge" / "key_metadata.json").write_text(json.dumps(
        {"keys": [{"name": "k", "provider": "groq", "expires_at": "2026-12-10"}]}
    ))
    config = {"limits_warning": {"key_expiry_warning_days": 7}}
    result = check_limits(config, tmp_path, NOW.date())
    assert isinstance(result, InspectionResult) and result.ok is False
    far = check_limits(config, tmp_path, (NOW - timedelta(days=30)).date())
    assert far.ok is True
