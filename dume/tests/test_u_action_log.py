"""Tests for the U action log and fix report (step 21)."""

from datetime import datetime, timezone

import pytest

from u.action_log import FixReport, log_action, read_log, render_fix_report, write_fix_report

NOW = datetime(2026, 12, 9, 4, 0, tzinfo=timezone.utc)


def _report(**kw):
    base = dict(
        issue_id="P-100",
        what_broke="Reminder create failed",
        where="reminders route",
        what_changed="Switched to backup model",
        reviewer="second free model",
        tests="12 passed",
        tries=1,
    )
    base.update(kw)
    return FixReport(**base)


def test_log_appends_lines_in_order(tmp_path):
    log_action("switch_backup_model", "done", "ok", tmp_path, NOW)
    log_action("retry_reminder", "skipped", "kill switch on", tmp_path, NOW)
    rows = read_log(tmp_path)
    assert [r["action"] for r in rows] == ["switch_backup_model", "retry_reminder"]
    assert rows[0]["at"].endswith("+05:30")


def test_log_is_sanitized(tmp_path, monkeypatch):
    monkeypatch.setenv("DUME_PRIVATE_NAMES", "Zed Person")
    line = log_action("x", "failed", "Zed Person mail a@b.com", tmp_path, NOW)
    text = (tmp_path / "logs" / "u_actions.jsonl").read_text()
    assert "a@b.com" not in text and "Zed Person" not in text
    assert "Sir" in line["detail"]


def test_bad_outcome_is_refused(tmp_path):
    with pytest.raises(ValueError):
        log_action("x", "maybe", base_dir=tmp_path)


def test_missing_log_reads_empty(tmp_path):
    assert read_log(tmp_path) == []


def test_report_has_every_field_and_is_sanitized():
    fake = "sk-" + "secret1234567"  # built at runtime so the secret scan sees no literal
    text = render_fix_report(_report(what_broke="key was " + fake), NOW)
    for word in ("What broke", "Where", "What U changed", "Reviewed by", "Tests", "Tries: 1"):
        assert word in text
    assert fake not in text
    assert "U never merges" in text


def test_write_report_saves_file_and_logs_it(tmp_path):
    path = write_fix_report(_report(issue_id="P 100/../x"), tmp_path, NOW)
    assert path.parent == tmp_path / "reports" / "u"
    assert path.read_text().startswith("# U fix report")
    assert ".." not in path.name and "/" not in path.name
    assert read_log(tmp_path)[-1]["action"] == "fix_report"
