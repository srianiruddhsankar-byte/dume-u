"""DUM-E Inspector (U-001, U-002, U-005, U-010).

Runs deterministic live diagnostics, latency/speed checks, synthetic CRUD
probes, and quick Q&A checks across Jarvis and configured target projects.

Safety boundaries:
- Zero AI at runtime: all checks and thresholds are deterministic.
- Never embeds raw secrets, API tokens, or personal data in requests, logs,
  or test fixtures; caller-supplied headers are passed through without logging.
- Sanitizes all network, timeout, and parse failures without raw tracebacks.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any

import httpx
import yaml

DEFAULT_LATENCY_THRESHOLDS: dict[str, int] = {
    "warning_ms": 2500,
    "critical_ms": 5000,
    "timeout_ms": 10000,
}

DEFAULT_RETRY_DELAY_SECONDS = 15.0
TEST_TAG = "[DUME-TEST]"
# Sent on every DUM-E request so Jarvis tags test items and mutes phone alerts.
TEST_RUN_HEADER = {"X-Dume-Test-Run": "true"}


@dataclass
class InspectionResult:
    """Result of a single target health, latency, or synthetic probe."""

    target: str
    ok: bool
    latency_ms: float | None = None
    status_code: int | None = None
    detail: str = ""
    latency_status: str = "ok"


HttpRequester = Callable[..., Any]


def _default_http_request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    json: Any = None,
    timeout: float = 10.0,
) -> Any:
    """Perform an HTTP request using httpx with redirects disabled."""
    return httpx.request(
        method=method,
        url=url,
        headers=headers,
        json=json,
        timeout=timeout,
        follow_redirects=False,
    )


def _with_test_header(http_request: HttpRequester | None) -> HttpRequester:
    """Wrap a requester so every call carries the X-Dume-Test-Run header."""
    base = _default_http_request if http_request is None else http_request

    def _request(method: str, url: str, **kwargs: Any) -> Any:
        merged = dict(TEST_RUN_HEADER)
        merged.update(kwargs.pop("headers", None) or {})
        return base(method, url, headers=merged, **kwargs)

    return _request


def load_config(config_path: str | Path = "config.yaml") -> dict[str, Any]:
    """Load DUM-E configuration from YAML and apply safe latency defaults."""
    path = Path(config_path)
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path.name}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError(f"Expected YAML mapping in {path.name}")

    thresholds = dict(DEFAULT_LATENCY_THRESHOLDS)
    if isinstance(raw.get("latency_thresholds"), Mapping):
        for key in DEFAULT_LATENCY_THRESHOLDS:
            value = raw["latency_thresholds"].get(key)
            if isinstance(value, int) and value > 0:
                thresholds[key] = value
    raw["latency_thresholds"] = thresholds
    return raw


def evaluate_latency(
    latency_ms: float,
    warning_ms: int = 2500,
    critical_ms: int = 5000,
    timeout_ms: int = 10000,
) -> str:
    """Classify a measured latency in milliseconds against configured thresholds."""
    if latency_ms >= timeout_ms:
        return "timeout"
    if latency_ms >= critical_ms:
        return "critical"
    if latency_ms >= warning_ms:
        return "warning"
    return "ok"


def _elapsed_ms(start_time: float, clock: Callable[[], float]) -> float:
    """Compute non-negative elapsed milliseconds from a monotonic clock."""
    return round(max(0.0, (clock() - start_time) * 1000.0), 2)


def cleanup_test_orphans(
    base_url: str,
    headers: Mapping[str, str] | None = None,
    timeout_ms: int = 10000,
    http_request: HttpRequester | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> InspectionResult:
    """Delete leftover [DUME-TEST] records before running synthetic checks."""
    requester = _with_test_header(http_request)
    url = f"{base_url.rstrip('/')}/test-cleanup"
    merged_headers = dict(headers or {})

    start = clock()
    try:
        response = requester(
            "DELETE",
            url,
            headers=merged_headers,
            timeout=timeout_ms / 1000.0,
        )
    except (httpx.TimeoutException, TimeoutError):
        return InspectionResult(
            target="test-cleanup",
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail="Orphan cleanup timed out.",
            latency_status="timeout",
        )
    except (httpx.RequestError, OSError) as exc:
        return InspectionResult(
            target="test-cleanup",
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail=f"Orphan cleanup failed ({type(exc).__name__}).",
        )

    elapsed = _elapsed_ms(start, clock)
    status_code = getattr(response, "status_code", None)
    ok = isinstance(status_code, int) and 200 <= status_code < 300
    detail = "Orphan cleanup OK" if ok else f"Unexpected HTTP status: {status_code}"
    return InspectionResult(
        target="test-cleanup",
        ok=ok,
        latency_ms=elapsed,
        status_code=status_code if isinstance(status_code, int) else None,
        detail=detail,
    )


def inspect_target(
    name: str,
    health_url: str,
    headers: Mapping[str, str] | None = None,
    timeout_ms: int = 10000,
    warning_ms: int = 2500,
    critical_ms: int = 5000,
    http_request: HttpRequester | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> InspectionResult:
    """Probe a target health endpoint, measure latency, and classify thresholds."""
    requester = _with_test_header(http_request)
    start = clock()
    try:
        response = requester("GET", health_url, headers=headers, timeout=timeout_ms / 1000.0)
    except (httpx.TimeoutException, TimeoutError):
        return InspectionResult(
            target=name,
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail="Health check timed out.",
            latency_status="timeout",
        )
    except (httpx.RequestError, OSError) as exc:
        return InspectionResult(
            target=name,
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail=f"Health check failed ({type(exc).__name__}).",
        )

    elapsed = _elapsed_ms(start, clock)
    latency_status = evaluate_latency(elapsed, warning_ms, critical_ms, timeout_ms)
    status_code = getattr(response, "status_code", None)
    http_ok = isinstance(status_code, int) and 200 <= status_code < 400
    ok = http_ok and latency_status != "timeout"
    detail = (
        f"HTTP {status_code} ({latency_status})"
        if http_ok
        else f"Unexpected HTTP status: {status_code}"
    )
    return InspectionResult(
        target=name,
        ok=ok,
        latency_ms=elapsed,
        status_code=status_code if isinstance(status_code, int) else None,
        detail=detail,
        latency_status=latency_status,
    )


def run_crud_check(
    resource: str,
    base_url: str,
    headers: Mapping[str, str] | None = None,
    timeout_ms: int = 10000,
    warning_ms: int = 2500,
    critical_ms: int = 5000,
    http_request: HttpRequester | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> InspectionResult:
    """Run a synthetic create-verify-delete probe for reminders, calendar, or notes."""
    requester = _with_test_header(http_request)
    root = f"{base_url.rstrip('/')}/{resource.lstrip('/')}"
    timeout_s = timeout_ms / 1000.0
    start = clock()

    try:
        create_resp = requester(
            "POST",
            root,
            headers=headers,
            json={"title": f"{TEST_TAG} {resource} check"},
            timeout=timeout_s,
        )
        create_code = getattr(create_resp, "status_code", None)
        if not isinstance(create_code, int) or not (200 <= create_code < 300):
            return InspectionResult(
                target=f"{resource}-crud",
                ok=False,
                latency_ms=_elapsed_ms(start, clock),
                status_code=create_code if isinstance(create_code, int) else None,
                detail=f"Create step failed with HTTP {create_code}",
            )

        payload = create_resp.json() if hasattr(create_resp, "json") else {}
        item_id = payload.get("id") if isinstance(payload, dict) else None
        item_url = f"{root}/{item_id}" if item_id is not None else root

        verify_resp = requester("GET", item_url, headers=headers, timeout=timeout_s)
        verify_code = getattr(verify_resp, "status_code", None)
        if not isinstance(verify_code, int) or not (200 <= verify_code < 300):
            return InspectionResult(
                target=f"{resource}-crud",
                ok=False,
                latency_ms=_elapsed_ms(start, clock),
                status_code=verify_code if isinstance(verify_code, int) else None,
                detail=f"Verify step failed with HTTP {verify_code}",
            )

        delete_resp = requester("DELETE", item_url, headers=headers, timeout=timeout_s)
        delete_code = getattr(delete_resp, "status_code", None)
        if not isinstance(delete_code, int) or not (200 <= delete_code < 300):
            return InspectionResult(
                target=f"{resource}-crud",
                ok=False,
                latency_ms=_elapsed_ms(start, clock),
                status_code=delete_code if isinstance(delete_code, int) else None,
                detail=f"Delete step failed with HTTP {delete_code}",
            )
    except (httpx.TimeoutException, TimeoutError):
        return InspectionResult(
            target=f"{resource}-crud",
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail=f"{resource} CRUD check timed out.",
            latency_status="timeout",
        )
    except (httpx.RequestError, OSError, ValueError, TypeError) as exc:
        return InspectionResult(
            target=f"{resource}-crud",
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail=f"{resource} CRUD check failed ({type(exc).__name__}).",
        )

    elapsed = _elapsed_ms(start, clock)
    latency_status = evaluate_latency(elapsed, warning_ms, critical_ms, timeout_ms)
    return InspectionResult(
        target=f"{resource}-crud",
        ok=latency_status != "timeout",
        latency_ms=elapsed,
        status_code=delete_code,
        detail=f"CRUD create-verify-delete OK ({latency_status})",
        latency_status=latency_status,
    )


def run_quick_qa_check(
    base_url: str,
    headers: Mapping[str, str] | None = None,
    timeout_ms: int = 10000,
    warning_ms: int = 2500,
    critical_ms: int = 5000,
    http_request: HttpRequester | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> InspectionResult:
    """Run a synthetic quick Q&A probe without personal data."""
    requester = _with_test_header(http_request)
    url = f"{base_url.rstrip('/')}/qa"
    start = clock()

    try:
        response = requester(
            "POST",
            url,
            headers=headers,
            json={"question": f"{TEST_TAG} Reply with OK."},
            timeout=timeout_ms / 1000.0,
        )
    except (httpx.TimeoutException, TimeoutError):
        return InspectionResult(
            target="quick-qa",
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail="Quick Q&A check timed out.",
            latency_status="timeout",
        )
    except (httpx.RequestError, OSError) as exc:
        return InspectionResult(
            target="quick-qa",
            ok=False,
            latency_ms=_elapsed_ms(start, clock),
            detail=f"Quick Q&A check failed ({type(exc).__name__}).",
        )

    elapsed = _elapsed_ms(start, clock)
    latency_status = evaluate_latency(elapsed, warning_ms, critical_ms, timeout_ms)
    status_code = getattr(response, "status_code", None)
    if not isinstance(status_code, int) or not (200 <= status_code < 300):
        return InspectionResult(
            target="quick-qa",
            ok=False,
            latency_ms=elapsed,
            status_code=status_code if isinstance(status_code, int) else None,
            detail=f"Unexpected HTTP status: {status_code}",
            latency_status=latency_status,
        )

    try:
        payload = response.json()
    except (ValueError, TypeError):
        payload = None

    answer = payload.get("answer") if isinstance(payload, dict) else None
    has_answer = isinstance(answer, str) and bool(answer.strip())
    ok = has_answer and latency_status != "timeout"
    detail = (
        f"Quick Q&A OK ({latency_status})"
        if has_answer
        else "Quick Q&A response missing non-empty answer."
    )
    return InspectionResult(
        target="quick-qa",
        ok=ok,
        latency_ms=elapsed,
        status_code=status_code,
        detail=detail,
        latency_status=latency_status,
    )


def run_with_two_strike_retry(
    check_fn: Callable[[], InspectionResult],
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> InspectionResult:
    """Apply the 2-strike retry rule: retry a transient failure once after delay."""
    first = check_fn()
    if first.ok:
        return first

    sleep_fn(retry_delay_seconds)
    second = check_fn()
    if second.ok:
        return InspectionResult(
            target=second.target,
            ok=True,
            latency_ms=second.latency_ms,
            status_code=second.status_code,
            detail=f"Passed on retry: {second.detail}".strip(),
            latency_status=second.latency_status,
        )

    return InspectionResult(
        target=second.target,
        ok=False,
        latency_ms=second.latency_ms,
        status_code=second.status_code,
        detail=f"Confirmed failure after 2-strike retry: {second.detail}".strip(),
        latency_status=second.latency_status,
    )


def run_core_synthetic_checks(
    base_url: str,
    headers: Mapping[str, str] | None = None,
    thresholds: Mapping[str, int] | None = None,
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    http_request: HttpRequester | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[InspectionResult]:
    """Run orphan cleanup followed by core synthetic checks with 2-strike retry."""
    cfg = dict(DEFAULT_LATENCY_THRESHOLDS)
    if thresholds:
        cfg.update(thresholds)

    cleanup = cleanup_test_orphans(
        base_url=base_url,
        headers=headers,
        timeout_ms=cfg["timeout_ms"],
        http_request=http_request,
        clock=clock,
    )

    probes: list[Callable[[], InspectionResult]] = [
        lambda: inspect_target(
            name="reachability",
            health_url=f"{base_url.rstrip('/')}/health",
            headers=headers,
            timeout_ms=cfg["timeout_ms"],
            warning_ms=cfg["warning_ms"],
            critical_ms=cfg["critical_ms"],
            http_request=http_request,
            clock=clock,
        ),
        lambda: run_crud_check(
            resource="reminders",
            base_url=base_url,
            headers=headers,
            timeout_ms=cfg["timeout_ms"],
            warning_ms=cfg["warning_ms"],
            critical_ms=cfg["critical_ms"],
            http_request=http_request,
            clock=clock,
        ),
        lambda: run_crud_check(
            resource="calendar",
            base_url=base_url,
            headers=headers,
            timeout_ms=cfg["timeout_ms"],
            warning_ms=cfg["warning_ms"],
            critical_ms=cfg["critical_ms"],
            http_request=http_request,
            clock=clock,
        ),
        lambda: run_crud_check(
            resource="notes",
            base_url=base_url,
            headers=headers,
            timeout_ms=cfg["timeout_ms"],
            warning_ms=cfg["warning_ms"],
            critical_ms=cfg["critical_ms"],
            http_request=http_request,
            clock=clock,
        ),
        lambda: run_quick_qa_check(
            base_url=base_url,
            headers=headers,
            timeout_ms=cfg["timeout_ms"],
            warning_ms=cfg["warning_ms"],
            critical_ms=cfg["critical_ms"],
            http_request=http_request,
            clock=clock,
        ),
    ]

    results = [cleanup]
    for probe in probes:
        results.append(
            run_with_two_strike_retry(
                probe,
                retry_delay_seconds=retry_delay_seconds,
                sleep_fn=sleep_fn,
            )
        )
    return results


def run_diagnostics(
    config: dict[str, Any],
    http_request: HttpRequester | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[InspectionResult]:
    """Run diagnostics across all enabled targets in the configuration."""
    thresholds = dict(DEFAULT_LATENCY_THRESHOLDS)
    if isinstance(config.get("latency_thresholds"), Mapping):
        thresholds.update(config["latency_thresholds"])

    results: list[InspectionResult] = []
    for target in config.get("targets", []):
        if not isinstance(target, Mapping) or not target.get("enabled", False):
            continue
        name = str(target.get("name") or "unknown")
        health_url = str(target.get("health_url") or "")
        result = run_with_two_strike_retry(
            lambda n=name, u=health_url: inspect_target(
                name=n,
                health_url=u,
                timeout_ms=thresholds["timeout_ms"],
                warning_ms=thresholds["warning_ms"],
                critical_ms=thresholds["critical_ms"],
                http_request=http_request,
                clock=clock,
            ),
            retry_delay_seconds=DEFAULT_RETRY_DELAY_SECONDS,
            sleep_fn=sleep_fn,
        )
        results.append(result)
    return results
