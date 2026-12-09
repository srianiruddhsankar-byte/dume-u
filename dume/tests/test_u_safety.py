"""Tests for U's safety rails (step 19)."""

import pytest

from u.guard_check import check
from u.safety import (
    ProtectedPathError,
    UPaused,
    blocked_paths,
    ensure_not_paused,
    guard_write,
    is_paused,
    is_protected,
)


@pytest.mark.parametrize(
    "path",
    [
        "dume/inspector.py",
        "dume/tests/test_core_skills.py",
        "./dume/run_patrol.py",
        "u/safety.py",
        "u/guard_check.py",
        "u/rollback_guard.py",
        "bridge/key_metadata.json",
        "config.yaml",
        ".github/workflows/ci.yml",
        ".gitleaks.toml",
        "u/../dume/x.py",
        "",
    ],
)
def test_protected_paths_are_refused(path):
    assert is_protected(path)
    with pytest.raises(ProtectedPathError):
        guard_write(path)


@pytest.mark.parametrize("path", ["u/safe_rules.py", "bridge/models.json", "reports/u/fix.md", "README.md"])
def test_ordinary_paths_are_allowed(path):
    assert not is_protected(path)
    guard_write(path)


def test_blocked_paths_lists_only_the_bad_ones():
    assert blocked_paths(["u/safe_rules.py", "dume/watchdog.py", "config.yaml"]) == [
        "config.yaml",
        "dume/watchdog.py",
    ]


def test_ci_check_fails_u_branch_touching_protected_path():
    ok, message = check("u/fix-reminder", ["u/safe_rules.py", ".github/workflows/ci.yml"])
    assert not ok
    assert ".github/workflows/ci.yml" in message


def test_ci_check_passes_clean_u_branch_and_other_branches():
    assert check("u/fix-reminder", ["u/safe_rules.py"])[0]
    assert check("claude/step-19", ["dume/inspector.py"])[0]


def test_kill_switch(tmp_path):
    assert not is_paused({"paused": False})
    assert is_paused({"paused": True})
    assert is_paused({})  # missing flag counts as paused

    cfg = tmp_path / "config.yaml"
    cfg.write_text("paused: true\n", encoding="utf-8")
    with pytest.raises(UPaused):
        ensure_not_paused(cfg)
    cfg.write_text("paused: false\n", encoding="utf-8")
    assert ensure_not_paused(cfg)["paused"] is False
    with pytest.raises(UPaused):
        ensure_not_paused(tmp_path / "missing.yaml")


def test_real_config_is_not_paused():
    assert ensure_not_paused("config.yaml")["paused"] is False
