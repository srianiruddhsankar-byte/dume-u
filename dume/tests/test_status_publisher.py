"""Tests for the report writer (step 12)."""

from datetime import datetime, timezone
import json
from pathlib import Path

from bridge.status_publisher import build_status, publish_status_report
from dume.inspector import InspectionResult, run_core_synthetic_checks
from dume.tests.fake_jarvis import FakeJarvis

NOW = datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc)  # 08:30 IST


def test_green_run_against_fake_jarvis_writes_all_three_files(tmp_path: Path) -> None:
    results = run_core_synthetic_checks(
        "https://jarvis.example.invalid", http_request=FakeJarvis(), sleep_fn=lambda _s: None
    )
    paths = publish_status_report(results, base_dir=tmp_path, now=NOW)

    status = json.loads(paths["status"].read_text())
    assert status["overall_status"] == "GREEN"
    assert status["morning_line"] == "All systems green, Sir."
    assert status["dume_heartbeat"]["last_run_at"] == "2026-12-08T08:30:00+05:30"
    assert status["dume_heartbeat"]["next_expected_before"] == "2026-12-08T13:00:00+05:30"
    assert set(status["checks"]) == {
        "cleanup", "api_reachable", "reminders", "calendar", "notes", "quick_qa"
    }

    log_lines = paths["log"].read_text().splitlines()
    assert len(log_lines) == 1 and json.loads(log_lines[0])["overall_status"] == "GREEN"
    assert "PASS" in paths["report"].read_text()

    publish_status_report(results, base_dir=tmp_path, now=NOW)
    assert len(paths["log"].read_text().splitlines()) == 2  # log is append-only


def test_failed_note_is_amber_and_jarvis_down_is_red() -> None:
    amber = build_status(
        [InspectionResult("reachability", True, 120.0), InspectionResult("notes-crud", False)],
        NOW,
    )
    assert amber["overall_status"] == "AMBER"
    assert "notes" in amber["morning_line"]

    red = build_status([InspectionResult("reachability", False)], NOW)
    assert red["overall_status"] == "RED"
    assert build_status([], NOW, self_ok=False)["overall_status"] == "RED"


def test_secrets_and_names_never_reach_the_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUME_PRIVATE_NAMES", "Testname")
    leak = InspectionResult(
        "quick-qa", False, detail="Testname got token=abc123 from a@b.co"
    )
    paths = publish_status_report([leak], base_dir=tmp_path, now=NOW)
    for path in paths.values():
        text = path.read_text()
        assert "Testname" not in text and "abc123" not in text and "a@b.co" not in text
    assert "detail" not in paths["log"].read_text()  # log keeps numbers only
