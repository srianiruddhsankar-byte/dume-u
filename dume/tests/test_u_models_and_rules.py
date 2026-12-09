"""Tests for the model order and safe rules (steps 23 and 24)."""

from datetime import datetime, timedelta, timezone
import json

import pytest

from u.models import load_models, pick_model
from u.safe_rules import cooldown_active, evaluate_safe_action

NOW = datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc)


def _m(i, role, prio, enabled=True, limit=100):
    return {"id": i, "provider": "p", "role": role, "priority": prio, "enabled": enabled, "daily_limit": limit}


MODELS = [_m("coder1", "coder", 1), _m("rev1", "reviewer", 2), _m("fb1", "fallback", 3), _m("fb2", "fallback", 4)]


def test_real_models_file_is_valid():
    assert len(load_models("bridge/models.json")) >= 3


def test_bad_models_file_is_refused(tmp_path):
    for body in ("not json", "{}", json.dumps({"models": [{"id": "x"}]})):
        f = tmp_path / "m.json"
        f.write_text(body)
        with pytest.raises(ValueError):
            load_models(f)
    with pytest.raises(ValueError):
        load_models(tmp_path / "missing.json")


def test_pick_by_role_then_fallback():
    assert pick_model(MODELS, "coder")["id"] == "coder1"
    assert pick_model(MODELS, "coder", exclude=["coder1"])["id"] == "fb1"


def test_pick_skips_disabled_offlist_and_used_up():
    models = [_m("a", "coder", 1, enabled=False), _m("b", "coder", 2, limit=5), _m("c", "coder", 3)]
    assert pick_model(models, "coder", allowlist=["b", "c"], used_today={"b": 5})["id"] == "c"
    assert pick_model(models, "coder", allowlist=["zzz"]) is None


def test_switch_backup_model_picks_next_fallback():
    d = evaluate_safe_action("model_rate_limited", models=MODELS, failing_model="fb1")
    assert d.allowed and d.action == "switch_backup_model" and d.model_id == "fb2"


def test_switch_escalates_when_no_backup():
    d = evaluate_safe_action("model_down", models=[_m("coder1", "coder", 1)], failing_model="coder1")
    assert not d.allowed and d.action == "escalate"


def test_other_safe_rules_and_unknown_issue():
    assert evaluate_safe_action("reminder_failed").action == "retry_failed_reminder"
    assert evaluate_safe_action("helper_down").action == "restart_helper"
    d = evaluate_safe_action("code_bug")
    assert not d.allowed and d.action == "escalate"


def test_kill_switch_and_cooldown_block_everything():
    assert not evaluate_safe_action("helper_down", config={"paused": True}).allowed
    assert evaluate_safe_action("helper_down", config={"paused": False}).allowed
    assert not evaluate_safe_action("helper_down", cooldown_active=True).allowed


def test_cooldown_window_from_log():
    row = {"issue": "I-1", "outcome": "done", "at": (NOW - timedelta(seconds=100)).isoformat()}
    assert cooldown_active("I-1", [row], 300, NOW)
    assert not cooldown_active("I-1", [row], 60, NOW)
    assert not cooldown_active("I-2", [row], 300, NOW)
    skipped = {**row, "outcome": "skipped"}
    assert not cooldown_active("I-1", [skipped], 300, NOW)
