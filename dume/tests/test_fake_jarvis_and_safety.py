"""Tests for the fake Jarvis, the leak guard and the kill switch flag (steps 1, 2, 5)."""

from pathlib import Path

import yaml

from dume.inspector import cleanup_test_orphans, run_core_synthetic_checks
from dume.sanitize import sanitize, scrub_names
from dume.tests.fake_jarvis import FakeJarvis

BASE = "https://jarvis.example.invalid"


def _run(fake: FakeJarvis) -> list:
    return run_core_synthetic_checks(BASE, http_request=fake, sleep_fn=lambda _s: None)


def test_full_check_run_against_fake_jarvis_passes_and_leaves_nothing() -> None:
    fake = FakeJarvis()
    results = _run(fake)
    assert len(results) == 6
    assert all(r.ok for r in results), [r.detail for r in results]
    assert fake.items == {}  # every test item was deleted again


def test_cleanup_removes_leftover_test_items_only() -> None:
    fake = FakeJarvis()
    fake.items = {"a": {"resource": "notes", "data": "[DUME-TEST] note"}}
    result = cleanup_test_orphans(BASE, http_request=fake)
    assert result.ok is True
    assert fake.items == {}


def test_jarvis_down_is_reported_after_retry() -> None:
    fake = FakeJarvis(down=True)
    results = _run(fake)
    assert not any(r.ok for r in results)
    assert "Confirmed failure" in results[1].detail


def test_one_broken_route_fails_only_that_check() -> None:
    fake = FakeJarvis(broken_paths={"/notes"})
    by_target = {r.target: r.ok for r in _run(fake)}
    assert by_target["notes-crud"] is False
    assert by_target["reminders-crud"] is True


def test_empty_answer_fails_quick_qa() -> None:
    by_target = {r.target: r.ok for r in _run(FakeJarvis(qa_answer=" "))}
    assert by_target["quick-qa"] is False


def test_fake_jarvis_refuses_requests_without_test_header() -> None:
    fake = FakeJarvis()
    assert fake("GET", f"{BASE}/health", headers={}).status_code == 403


def test_sanitize_cleans_nested_data_and_private_names(monkeypatch) -> None:
    monkeypatch.setenv("DUME_PRIVATE_NAMES", "Testname, Otherperson")
    data = {
        "detail": "testname asked; mail a@b.co token=abc123",
        "items": ["Otherperson called", 5],
        "password": "x",
    }
    clean = sanitize(data)
    text = str(clean)
    assert "testname" not in text.lower() and "Otherperson" not in text
    assert "Sir asked" in clean["detail"]
    assert "a@b.co" not in text and "abc123" not in text
    assert clean["password"] == "[REDACTED]"
    assert clean["items"][1] == 5


def test_scrub_names_without_env_changes_nothing() -> None:
    assert scrub_names("hello there", env={}) == "hello there"


def test_config_has_kill_switch_off_by_default() -> None:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    assert config["paused"] is False
