"""Core skill unit tests for DUM-E (U-002, U-008, U-011)."""

import ast
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx
import pytest

from dume.inspector import (
    InspectionResult,
    cleanup_test_orphans,
    evaluate_latency,
    inspect_target,
    load_config,
    run_core_synthetic_checks,
    run_crud_check,
    run_diagnostics,
    run_quick_qa_check,
    run_with_two_strike_retry,
)
from dume.limits_checker import (
    check_android_build_status,
    check_key_expirations,
    check_usage_limits,
    clamp_percent,
    estimate_usage_percent,
    load_key_metadata,
    parse_groq_rate_limit_headers,
)
from dume.mistake_compiler import (
    MistakeRecord,
    compile_mistake_to_test,
    normalize_mistake_record,
    scrub_mapping,
    scrub_text,
    slugify_identifier,
)
from dume.self_health import (
    SelfHealthReport,
    check_https_reachability,
    check_required_env_vars,
    check_self_health,
    compute_weekly_health_score,
    get_missing_env_vars,
    validate_required_configs,
)


@dataclass
class _StubResponse:
    status_code: int


def test_compute_weekly_health_score() -> None:
    """Verify weekly health score calculation for normal and boundary totals."""
    assert compute_weekly_health_score(96, 100) == 96.0
    assert compute_weekly_health_score(0, 0) == 0.0
    assert compute_weekly_health_score(-1, 10) == 0.0
    assert compute_weekly_health_score(12, 10) == 100.0


def test_validate_required_configs_in_repo_root() -> None:
    """Verify starter config.yaml and bridge JSON files parse cleanly."""
    results = validate_required_configs(Path("."))
    assert len(results) == 3
    assert all(result.ok for result in results)


def test_validate_required_configs_missing_and_invalid(tmp_path: Path) -> None:
    """Verify missing and malformed config files are reported cleanly."""
    (tmp_path / "bridge").mkdir()
    (tmp_path / "config.yaml").write_text("latency_thresholds: [unclosed\n", encoding="utf-8")
    (tmp_path / "bridge" / "models.json").write_text("[]", encoding="utf-8")

    results = {res.name: res for res in validate_required_configs(tmp_path)}
    assert not results[(tmp_path / "config.yaml").as_posix()].ok
    assert "Invalid YAML" in results[(tmp_path / "config.yaml").as_posix()].detail
    assert not results[(tmp_path / "bridge" / "models.json").as_posix()].ok
    assert "Expected mapping/object" in results[(tmp_path / "bridge" / "models.json").as_posix()].detail
    assert not results[(tmp_path / "bridge" / "key_metadata.json").as_posix()].ok
    assert "Missing file" in results[(tmp_path / "bridge" / "key_metadata.json").as_posix()].detail


def test_env_var_presence_never_exposes_values() -> None:
    """Verify env var checks return booleans/names only and never leak values."""
    fake_env = {"PRESENT_VAR": "placeholder-value-not-secret", "EMPTY_VAR": ""}
    status = check_required_env_vars(["PRESENT_VAR", "EMPTY_VAR", "MISSING_VAR"], environ=fake_env)
    assert status == {
        "PRESENT_VAR": True,
        "EMPTY_VAR": False,
        "MISSING_VAR": False,
    }

    missing = get_missing_env_vars(["PRESENT_VAR", "EMPTY_VAR", "MISSING_VAR"], environ=fake_env)
    assert missing == ["EMPTY_VAR", "MISSING_VAR"]


def test_check_https_reachability_success_and_failures() -> None:
    """Verify HTTPS reachability handles success, HTTP errors, timeouts, and scheme checks."""
    ok_result = check_https_reachability(
        url="https://example.invalid/health",
        http_get=lambda url, timeout: _StubResponse(200),
    )
    assert ok_result.ok
    assert ok_result.detail == "HTTP 200"

    bad_status = check_https_reachability(
        url="https://example.invalid/health",
        http_get=lambda url, timeout: _StubResponse(503),
    )
    assert not bad_status.ok
    assert "503" in bad_status.detail

    def _raise_timeout(url: str, timeout: float) -> None:
        raise httpx.ReadTimeout("timed out")

    timeout_result = check_https_reachability(
        url="https://example.invalid/health",
        http_get=_raise_timeout,
    )
    assert not timeout_result.ok
    assert "timed out" in timeout_result.detail

    def _raise_connect_error(url: str, timeout: float) -> None:
        raise httpx.ConnectError("connection refused")

    error_result = check_https_reachability(
        url="https://example.invalid/health",
        http_get=_raise_connect_error,
    )
    assert not error_result.ok
    assert "ConnectError" in error_result.detail

    http_scheme = check_https_reachability(url="http://example.invalid/health")
    assert not http_scheme.ok
    assert "HTTPS" in http_scheme.detail


def test_check_self_health_end_to_end() -> None:
    """Verify check_self_health aggregates config, env, and HTTPS checks."""
    report = check_self_health(
        base_dir=Path("."),
        required_env_vars=["DUME_TEST_VAR"],
        reachability_url="https://example.invalid/health",
        http_get=lambda url, timeout: _StubResponse(204),
        environ={"DUME_TEST_VAR": "configured"},
    )
    assert isinstance(report, SelfHealthReport)
    assert report.healthy is True
    assert report.checks_passed == 5
    assert report.checks_total == 5
    assert report.weekly_score_percent == 100.0

    degraded = check_self_health(
        base_dir=Path("."),
        required_env_vars=["DUME_MISSING_VAR"],
        reachability_url="https://example.invalid/health",
        http_get=lambda url, timeout: _StubResponse(204),
        environ={},
    )
    assert degraded.healthy is False
    assert degraded.checks_passed == 4
    assert degraded.checks_total == 5
    assert degraded.weekly_score_percent == 80.0
    assert "DUME_MISSING_VAR" in degraded.notes


@dataclass
class _StubJsonResponse:
    status_code: int
    payload: object

    def json(self) -> object:
        return self.payload


def test_clamp_and_quota_estimation() -> None:
    """Verify percentage clamping and request-count quota estimation."""
    assert clamp_percent(-5.0) == 0.0
    assert clamp_percent(120.5) == 100.0
    assert estimate_usage_percent(0, 1000) == 0.0
    assert estimate_usage_percent(850, 1000) == 85.0
    assert estimate_usage_percent(1200, 1000) == 100.0
    assert estimate_usage_percent(10, 0) == 100.0


def test_parse_groq_rate_limit_headers() -> None:
    """Verify Groq rate-limit header parsing across request and token headers."""
    headers = {
        "X-RateLimit-Limit-Requests": "100",
        "X-RateLimit-Remaining-Requests": "20",
        "X-RateLimit-Limit-Tokens": "1000",
        "X-RateLimit-Remaining-Tokens": "50",
    }
    assert parse_groq_rate_limit_headers(headers) == 95.0
    assert parse_groq_rate_limit_headers({}) is None
    assert parse_groq_rate_limit_headers({"x-ratelimit-limit-requests": "0", "x-ratelimit-remaining-requests": "0"}) is None


def test_check_usage_limits_thresholds() -> None:
    """Verify warning and critical quota warnings across header and count providers."""
    models = [
        {
            "provider": "groq",
            "headers": {
                "x-ratelimit-limit-requests": "100",
                "x-ratelimit-remaining-requests": "4",
            },
        },
        {
            "provider": "google",
            "used_today": 820,
            "daily_limit": 1000,
        },
        {
            "provider": "disabled-provider",
            "enabled": False,
            "usage_percent": 99,
        },
    ]
    warnings = check_usage_limits(models, warning_percent=80, critical_percent=95)
    assert len(warnings) == 2
    assert warnings[0].provider == "groq"
    assert warnings[0].severity == "critical"
    assert warnings[1].provider == "google"
    assert warnings[1].severity == "warning"


def test_check_key_expirations_deterministic() -> None:
    """Verify key rotation/expiry checks against a deterministic reference date."""
    keys = [
        {
            "name": "soon_key",
            "provider": "groq",
            "created_on": "2026-09-15",
            "rotate_after_days": 90,
        },
        {
            "name": "overdue_key",
            "provider": "github",
            "created_on": "2026-08-01",
            "rotate_after_days": 90,
        },
        {
            "name": "healthy_key",
            "provider": "google",
            "expires_at": "2027-06-01",
        },
    ]
    warnings = check_key_expirations(keys, warning_days=7, reference_date=date(2026, 12, 8))
    assert len(warnings) == 2
    assert warnings[0].severity == "warning"
    assert "6 day(s)" in warnings[0].message
    assert warnings[1].severity == "critical"
    assert "overdue" in warnings[1].message

    repo_keys = load_key_metadata(Path("bridge/key_metadata.json"))
    assert len(repo_keys) >= 1


def test_check_android_build_status() -> None:
    """Verify Android workflow status parsing, error handling, and repo validation."""
    ok_status = check_android_build_status(
        repo="example-owner/jarvis",
        http_get=lambda url, timeout: _StubJsonResponse(
            200,
            {"workflow_runs": [{"status": "completed", "conclusion": "success"}]},
        ),
    )
    assert ok_status.ok is True
    assert ok_status.conclusion == "success"

    failed_status = check_android_build_status(
        repo="example-owner/jarvis",
        http_get=lambda url, timeout: _StubJsonResponse(
            200,
            {"workflow_runs": [{"status": "completed", "conclusion": "failure"}]},
        ),
    )
    assert failed_status.ok is False
    assert failed_status.conclusion == "failure"

    def _raise_timeout(url: str, timeout: float) -> None:
        raise httpx.ReadTimeout("timed out")

    timeout_status = check_android_build_status(
        repo="example-owner/jarvis",
        http_get=_raise_timeout,
    )
    assert timeout_status.ok is False
    assert timeout_status.conclusion == "unreachable"

    invalid_repo = check_android_build_status(repo="invalid-repo-name")
    assert invalid_repo.ok is False
    assert invalid_repo.conclusion == "invalid"


def test_inspector_load_config_and_latency_thresholds(tmp_path: Path) -> None:
    """Verify config.yaml loading and latency threshold classification."""
    cfg = load_config(Path("config.yaml"))
    assert cfg["latency_thresholds"]["warning_ms"] == 2500
    assert cfg["latency_thresholds"]["critical_ms"] == 5000
    assert cfg["latency_thresholds"]["timeout_ms"] == 10000

    assert evaluate_latency(500.0) == "ok"
    assert evaluate_latency(2600.0) == "warning"
    assert evaluate_latency(5200.0) == "critical"
    assert evaluate_latency(10000.0) == "timeout"

    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.yaml")


def test_cleanup_test_orphans_sends_delete_and_headers() -> None:
    """Verify pre-run [DUME-TEST] orphan cleanup calls DELETE /test-cleanup."""
    recorded: list[tuple[str, str, dict[str, str]]] = []

    def _stub_request(method: str, url: str, **kwargs: object) -> _StubJsonResponse:
        headers = dict(kwargs.get("headers") or {})  # type: ignore[arg-type]
        recorded.append((method, url, headers))
        return _StubJsonResponse(200, {"deleted": 2})

    result = cleanup_test_orphans(
        base_url="https://jarvis.example.invalid",
        headers={"X-Client": "dume-inspector"},
        http_request=_stub_request,
    )
    assert result.ok is True
    assert recorded == [
        (
            "DELETE",
            "https://jarvis.example.invalid/test-cleanup",
            {"X-Dume-Test-Run": "true", "X-Client": "dume-inspector"},
        )
    ]


def test_two_strike_retry_rule() -> None:
    """Verify 2-strike retry retries once after delay and confirms on 2nd failure."""
    sleeps: list[float] = []

    # Transient failure -> passes on retry
    attempts = [
        InspectionResult(target="probe", ok=False, detail="HTTP 503"),
        InspectionResult(target="probe", ok=True, detail="HTTP 200"),
    ]
    recovered = run_with_two_strike_retry(
        lambda: attempts.pop(0),
        retry_delay_seconds=15.0,
        sleep_fn=sleeps.append,
    )
    assert recovered.ok is True
    assert "Passed on retry" in recovered.detail
    assert sleeps == [15.0]

    # Persistent failure -> confirmed failure
    sleeps.clear()
    persistent = [
        InspectionResult(target="probe", ok=False, detail="HTTP 500"),
        InspectionResult(target="probe", ok=False, detail="HTTP 500"),
    ]
    failed = run_with_two_strike_retry(
        lambda: persistent.pop(0),
        retry_delay_seconds=15.0,
        sleep_fn=sleeps.append,
    )
    assert failed.ok is False
    assert "Confirmed failure after 2-strike retry" in failed.detail
    assert sleeps == [15.0]


def test_core_synthetic_checks_and_diagnostics() -> None:
    """Verify CRUD, quick Q&A, core synthetic suite, and target diagnostics."""
    calls: list[tuple[str, str]] = []
    ticks = iter([0.0, 0.1] * 30)

    def _stub_http(method: str, url: str, **kwargs: object) -> _StubJsonResponse:
        calls.append((method, url))
        if method == "POST" and url.endswith("/qa"):
            return _StubJsonResponse(200, {"answer": "OK"})
        if method == "POST":
            return _StubJsonResponse(201, {"id": "test-123"})
        return _StubJsonResponse(200, {"id": "test-123", "status": "ok"})

    crud_res = run_crud_check(
        resource="reminders",
        base_url="https://jarvis.example.invalid",
        http_request=_stub_http,
        clock=lambda: next(ticks),
    )
    assert crud_res.ok is True
    assert ("POST", "https://jarvis.example.invalid/reminders") in calls
    assert ("GET", "https://jarvis.example.invalid/reminders/test-123") in calls
    assert ("DELETE", "https://jarvis.example.invalid/reminders/test-123") in calls

    qa_res = run_quick_qa_check(
        base_url="https://jarvis.example.invalid",
        http_request=_stub_http,
        clock=lambda: next(ticks),
    )
    assert qa_res.ok is True

    suite = run_core_synthetic_checks(
        base_url="https://jarvis.example.invalid",
        http_request=_stub_http,
        sleep_fn=lambda _s: None,
        clock=lambda: next(ticks),
    )
    assert len(suite) == 6
    assert all(item.ok for item in suite)

    cfg = load_config(Path("config.yaml"))
    diag = run_diagnostics(cfg, http_request=_stub_http, sleep_fn=lambda _s: None, clock=lambda: next(ticks))
    assert len(diag) == 1
    assert diag[0].target == "jarvis"
    assert diag[0].ok is True

    slow_ticks = iter([0.0, 3.0])
    warn_res = inspect_target(
        name="jarvis",
        health_url="https://jarvis.example.invalid/health",
        http_request=_stub_http,
        clock=lambda: next(slow_ticks),
    )
    assert warn_res.ok is True
    assert warn_res.latency_status == "warning"


def test_mistake_compiler_scrubbing() -> None:
    """Verify tokens, PII, and tracebacks are scrubbed from text and mappings."""
    raw = (
        "Contact test-user@example.invalid or +1-555-010-9999 with "
        "token=placeholder123 and sk-fake00000000.\n"
        "Traceback (most recent call last):\n"
        '  File "app.py", line 10, in run\n'
        "    raise RuntimeError('boom')"
    )
    cleaned = scrub_text(raw)
    assert "test-user@example.invalid" not in cleaned
    assert "555-010-9999" not in cleaned
    assert "placeholder123" not in cleaned
    assert "sk-fake00000000" not in cleaned
    assert "Traceback (most recent call last):" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED_TOKEN]" in cleaned
    assert "[REDACTED_TRACEBACK]" in cleaned

    scrubbed_dict = scrub_mapping(
        {
            "api_key": "placeholder",
            "nested": {"email": "someone@example.invalid", "note": "Bearer fake_tok_12345"},
        }
    )
    assert scrubbed_dict["api_key"] == "[REDACTED]"
    assert scrubbed_dict["nested"]["email"] == "[REDACTED]"
    assert "fake_tok_12345" not in scrubbed_dict["nested"]["note"]


def test_mistake_compiler_normalization_and_generation(tmp_path: Path) -> None:
    """Verify mistake normalization and deterministic pytest file generation."""
    assert slugify_identifier("M-001/Auth") == "m_001_auth"

    with pytest.raises(ValueError):
        normalize_mistake_record(
            MistakeRecord(
                mistake_id="",
                target="jarvis",
                summary="empty id",
                expected_behavior="pass",
                observed_behavior="fail",
            )
        )

    record = MistakeRecord(
        mistake_id="M-007",
        target="jarvis",
        summary="Reminder failed for test-user@example.invalid",
        expected_behavior="Returns HTTP 200",
        observed_behavior="Returned HTTP 500 with sk-fake12345678",
    )
    generated_path = compile_mistake_to_test(record, output_dir=tmp_path)
    assert generated_path.name == "test_regression_m_007.py"
    assert generated_path.is_file()

    content = generated_path.read_text(encoding="utf-8")
    assert "test-user@example.invalid" not in content
    assert "sk-fake12345678" not in content
    assert "[REDACTED_EMAIL]" in content
    assert "[REDACTED_TOKEN]" in content
    ast.parse(content)



