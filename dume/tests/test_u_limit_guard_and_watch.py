"""Tests for the limit guard and model watch (steps 25 and 26)."""

from u.limit_guard import plan_moves, used_percent
from u.model_watch import Observation, judge_all, judge_model, safe_issue_type


def _m(i, role, prio, limit=100):
    return {"id": i, "provider": "p", "role": role, "priority": prio, "enabled": True, "daily_limit": limit}


MODELS = [_m("c1", "coder", 1), _m("c2", "coder", 2), _m("r1", "reviewer", 3), _m("f1", "fallback", 4)]


def test_no_move_below_warning():
    assert plan_moves(MODELS, {"c1": 50}, 80) == []


def test_move_to_next_model_before_limit():
    moves = plan_moves(MODELS, {"c1": 85}, 80)
    assert len(moves) == 1
    assert (moves[0].role, moves[0].from_model, moves[0].to_model) == ("coder", "c1", "c2")
    assert moves[0].used_percent == 85.0


def test_move_goes_to_fallback_and_skips_busy_models():
    moves = plan_moves(MODELS, {"c1": 90, "c2": 95}, 80)
    assert moves[0].to_model == "f1"


def test_nothing_to_move_to_is_reported():
    moves = plan_moves([_m("c1", "coder", 1)], {"c1": 99}, 80)
    assert moves[0].to_model is None


def test_used_percent_handles_zero_limit():
    assert used_percent({"id": "x", "daily_limit": 0}, {"x": 3}) == 300.0


def _obs(n, **kw):
    return [Observation("m", **kw) for _ in range(n)]


def test_healthy_and_not_enough_data():
    assert judge_model(_obs(5, ok=True, latency_ms=500)).healthy
    assert judge_model(_obs(2, ok=False)).healthy  # too few samples to judge
    assert judge_model([]).healthy


def test_failing_slow_bad_and_gone():
    assert judge_model(_obs(4, ok=False)).problem == "failing"
    assert judge_model(_obs(4, ok=True, latency_ms=9000)).problem == "slow"
    assert judge_model(_obs(4, ok=True, latency_ms=100, answer_ok=False)).problem == "bad_answers"
    gone = _obs(1, ok=True, latency_ms=1) + _obs(1, ok=False, status_code=404)
    assert judge_model(gone).problem == "gone"  # even with little data


def test_judge_all_groups_by_model_and_maps_issue():
    rows = _obs(4, ok=True, latency_ms=100) + [Observation("z", False) for _ in range(4)]
    verdicts = judge_all(rows)
    assert [v.model_id for v in verdicts] == ["m", "z"]
    assert safe_issue_type(verdicts[0]) is None
    assert safe_issue_type(verdicts[1]) == "model_down"
