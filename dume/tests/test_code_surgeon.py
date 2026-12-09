"""Tests for the code surgeon loop (steps 27 and 28)."""

from u.code_surgeon import MAX_CHANGED_LINES, branch_for, propose_branch_fix

SRC = "def f():\n    return 1\n"
FIXED = "def f():\n    return 2\n"


def _run(coder, reviewer=lambda p: "APPROVE", tests=lambda p, t: (True, "ok"), path="app/mod.py", **kw):
    return propose_branch_fix("P-9", path, SRC, "returns wrong value", coder, reviewer, tests, **kw)


def test_happy_path_first_try():
    a = _run(lambda p: FIXED)
    assert a.outcome == "ready" and a.tests_passed and a.attempt_number == 1
    assert a.fixed_text == FIXED and "-    return 1" in a.diff and a.branch_name == "u/fix-p-9"


def test_only_failing_file_and_summary_are_sent():
    seen = []
    _run(lambda p: (seen.append(p), FIXED)[1])
    assert "returns wrong value" in seen[0] and SRC in seen[0]


def test_reviewer_reject_then_retry_with_reason():
    prompts, replies = [], iter(["REJECT: looks risky", "APPROVE"])
    a = _run(lambda p: (prompts.append(p), FIXED)[1], reviewer=lambda p: next(replies))
    assert a.outcome == "ready" and a.attempt_number == 2
    assert "looks risky" in prompts[1]


def test_failing_tests_use_up_three_tries_then_escalate():
    calls = []
    a = _run(lambda p: (calls.append(1), FIXED)[1], tests=lambda p, t: (False, "1 failed"))
    assert a.outcome == "escalated" and len(calls) == 3 and not a.tests_passed
    assert not a.fixed_text


def test_max_attempts_is_capped_at_three():
    calls = []
    _run(lambda p: (calls.append(1), SRC)[1], max_attempts=10)
    assert len(calls) == 3


def test_big_change_and_no_change_are_rejected():
    big = SRC + "".join(f"x{i} = {i}\n" for i in range(MAX_CHANGED_LINES + 1))
    assert _run(lambda p: big).outcome == "escalated"
    assert _run(lambda p: SRC).outcome == "escalated"


def test_protected_file_is_never_touched():
    called = []
    a = _run(lambda p: (called.append(1), FIXED)[1], path="dume/inspector.py")
    assert a.outcome == "escalated" and not called


def test_ai_errors_are_plain_notes_not_crashes():
    def boom(p):
        raise RuntimeError("secret traceback")
    a = _run(boom)
    assert a.outcome == "escalated" and "traceback" not in " ".join(a.notes)
    b = _run(lambda p: FIXED, reviewer=boom)
    assert b.outcome == "escalated"


def test_branch_names_start_with_u():
    assert branch_for("P 12/../x").startswith("u/fix-")
