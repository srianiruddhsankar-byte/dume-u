"""Tests for proactive suggestions and the four changelogs (steps 31 and 32)."""

from datetime import datetime, timedelta, timezone
import json

from u.changelogs import build_changelogs, write_changelogs
from u.model_watch import Observation
from u.suggestions import faster_model, repeated_asks, slow_tools, write_suggestions

NOW = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)


def _obs(model, ms, n=5):
    return [Observation(model, True, ms) for _ in range(n)]


def test_faster_model_only_when_clearly_faster():
    s = faster_model(_obs("slow", 4000) + _obs("quick", 1000), "slow")
    assert s and "quick" in s.text
    assert faster_model(_obs("slow", 4000) + _obs("meh", 3500), "slow") is None
    assert faster_model(_obs("slow", 4000, n=2) + _obs("quick", 1000), "slow") is None


def test_slow_tools_and_repeated_asks():
    runs = [{"checks": {"notes": {"latency_ms": 3000}, "health": {"latency_ms": 100}}} for _ in range(3)]
    assert [s.text.split(" is")[0] for s in slow_tools(runs)] == ["notes"]
    asks = ["Weather today", "weather  today", "WEATHER today", "news"]
    found = repeated_asks(asks)
    assert len(found) == 1 and "weather today" in found[0].text


def test_suggestions_file_is_sanitized(tmp_path):
    s = repeated_asks(["email a@b.com"] * 3)
    data = json.loads(write_suggestions(s, tmp_path).read_text())
    assert "a@b.com" not in json.dumps(data) and "Sir approves" in data["note"]


def _t(days):
    return (NOW - timedelta(days=days)).isoformat()


def test_four_changelogs_cover_only_this_week(tmp_path):
    runs = [{"run_at": _t(1), "overall_status": "GREEN"}, {"run_at": _t(2), "overall_status": "RED"},
            {"run_at": _t(10), "overall_status": "RED"}]
    acts = [{"at": _t(1), "action": "fix", "outcome": "done", "issue": "P-1"},
            {"at": _t(3), "action": "switch_backup_model", "outcome": "done"},
            {"at": _t(9), "action": "fix", "outcome": "failed", "issue": "P-0"}]
    pages = build_changelogs(NOW, runs, acts, ["Faster replies (PR 5)"])
    assert "Patrol runs: 2" in pages["dume"] and "Red runs: 1" in pages["dume"] and "Green: 50%" in pages["dume"]
    assert "Actions: 2" in pages["u"]
    assert "P-1: done" in pages["fixes"] and "P-0" not in pages["fixes"]
    assert "Faster replies" in pages["jarvis"]
    paths = write_changelogs(pages, tmp_path)
    assert sorted(p.name for p in paths) == [
        "changelog_dume.md", "changelog_fixes.md", "changelog_jarvis.md", "changelog_u.md"]


def test_empty_week_is_plain():
    pages = build_changelogs(NOW, [], [])
    assert "No changes recorded" in pages["jarvis"] and "No fixes this week" in pages["fixes"]
    assert "no runs" in pages["dume"]
