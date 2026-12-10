"""Step 34 (U-014): numbers behind the dashboard gauges for limits and expiring keys."""

from datetime import date
from pathlib import Path

from dume.limits_checker import gauge_summary, key_due_date

TODAY = date(2026, 12, 10)
APP = (Path(__file__).resolve().parents[2] / "dashboard" / "app.js").read_text(encoding="utf-8")


def test_quota_percent_from_counts_headers_or_unknown() -> None:
    models = [
        {"id": "a", "provider": "google", "role": "coder", "daily_limit": 1000, "used_today": 850},
        {"id": "b", "provider": "groq", "role": "fallback", "daily_limit": 100,
         "headers": {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "40"}},
        {"id": "c", "provider": "openrouter", "role": "reviewer", "daily_limit": 50},
        {"id": "off", "provider": "x", "enabled": False, "used_today": 5, "daily_limit": 5},
    ]
    quotas = gauge_summary(models, [], TODAY)["quotas"]
    assert [(q["model"], q["used_percent"]) for q in quotas] == [("a", 85.0), ("b", 60.0), ("c", None)]


def test_key_days_left_from_expiry_or_rotation_window() -> None:
    keys = [
        {"name": "k1", "provider": "groq", "env_var": "GROQ_API_KEY", "expires_at": "2026-12-15"},
        {"name": "k2", "provider": "github", "created_on": "2026-09-01", "rotation_days": 90},
        {"name": "k3", "provider": "github", "expires_at": None, "rotation_days": 90},
    ]
    out = gauge_summary([], keys, TODAY)["keys"]
    assert [(k["name"], k["days_left"]) for k in out] == [("k1", 5), ("k2", -10), ("k3", None)]
    assert out[1]["due"] == "2026-11-30" and out[1]["rotation_days"] == 90
    assert all("env_var" not in k for k in out)  # never publish env var names
    assert key_due_date({"expires_at": "bad"}) is None


def test_thresholds_are_passed_through() -> None:
    summary = gauge_summary([], [], TODAY, warning_percent=70, critical_percent=90, key_warning_days=14)
    assert (summary["warning_percent"], summary["critical_percent"], summary["key_warning_days"]) == (70, 90, 14)


def test_dashboard_has_the_gauge_boxes_and_alerts() -> None:
    for part in ("healthBox()", "quotaBox()", "keyBox()", "latencyBox()", "prBox()"):
        assert part in APP, part
    assert "data.status?.limits" in APP  # reads DUM-E's published numbers
    assert "daily limit" in APP and "daysText(k.days)" in APP  # alerts before anything runs out
