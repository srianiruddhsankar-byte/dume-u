"""DUM-E Limits Checker (U-002, U-006, U-014).

Monitors free-tier AI rate limits, daily quotas, API key rotation/expiry
metadata, and Android build workflow status deterministically without AI at
runtime.

Safety boundaries:
- Never reads, logs, or returns raw secret/token values; only inspects
  metadata fields (such as env var names, dates, and rotation windows).
- Never embeds credentials or personal data in HTTP requests or test fixtures.
- Sanitizes all network, timeout, and parse errors without exposing raw
  tracebacks.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path
from typing import Any

import httpx


@dataclass(frozen=True)
class LimitWarning:
    """Represents a quota or key-expiry warning."""

    provider: str
    kind: str  # "quota" or "expiry"
    severity: str  # "warning" or "critical"
    message: str


@dataclass(frozen=True)
class WorkflowStatus:
    """Sanitized status of a CI/CD build workflow (e.g., Android build)."""

    workflow: str
    ok: bool
    conclusion: str
    detail: str = ""


def clamp_percent(value: float) -> float:
    """Clamp a percentage value cleanly to the [0.0, 100.0] range."""
    return round(max(0.0, min(100.0, float(value))), 2)


def parse_groq_rate_limit_headers(headers: Mapping[str, str]) -> float | None:
    """Parse Groq-style rate-limit headers into a usage percentage (0-100).

    Checks request and token limit/remaining header pairs case-insensitively
    and returns the highest utilization percentage, or None if unavailable.
    """
    lowered = {k.lower(): v for k, v in headers.items()}
    pairs = (
        ("x-ratelimit-limit-requests", "x-ratelimit-remaining-requests"),
        ("x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens"),
    )
    percentages: list[float] = []
    for limit_key, remaining_key in pairs:
        if limit_key not in lowered or remaining_key not in lowered:
            continue
        try:
            limit = float(lowered[limit_key])
            remaining = float(lowered[remaining_key])
        except (TypeError, ValueError):
            continue
        if limit <= 0:
            continue
        used_pct = ((limit - remaining) / limit) * 100.0
        percentages.append(clamp_percent(used_pct))

    return max(percentages) if percentages else None


def estimate_usage_percent(used_count: int, daily_limit: int) -> float:
    """Estimate daily quota usage percentage for providers without live headers."""
    if used_count <= 0:
        return 0.0
    if daily_limit <= 0:
        return 100.0
    return clamp_percent((used_count / daily_limit) * 100.0)


def entry_usage_percent(entry: Mapping[str, Any]) -> float | None:
    """Usage percent for one model entry, or None when nothing is known yet."""
    if isinstance(entry.get("usage_percent"), (int, float)):
        return clamp_percent(float(entry["usage_percent"]))
    if isinstance(entry.get("headers"), Mapping):
        return parse_groq_rate_limit_headers(entry["headers"])
    if "used_today" in entry and "daily_limit" in entry:
        return estimate_usage_percent(int(entry["used_today"]), int(entry["daily_limit"]))
    return None


def check_usage_limits(
    models_config: list[dict[str, Any]],
    warning_percent: int = 80,
    critical_percent: int = 95,
) -> list[LimitWarning]:
    """Check model usage against warning and critical percentage thresholds."""
    warnings: list[LimitWarning] = []
    for entry in models_config:
        if entry.get("enabled") is False:
            continue

        provider = str(entry.get("provider") or entry.get("id") or "unknown")
        usage_pct = entry_usage_percent(entry)

        if usage_pct is None:
            continue

        if usage_pct >= critical_percent:
            warnings.append(
                LimitWarning(
                    provider=provider,
                    kind="quota",
                    severity="critical",
                    message=f"{provider} daily quota at {usage_pct}% (critical >= {critical_percent}%).",
                )
            )
        elif usage_pct >= warning_percent:
            warnings.append(
                LimitWarning(
                    provider=provider,
                    kind="quota",
                    severity="warning",
                    message=f"{provider} daily quota at {usage_pct}% (warning >= {warning_percent}%).",
                )
            )

    return warnings


def load_key_metadata(path: Path | str = Path("bridge/key_metadata.json")) -> list[dict[str, Any]]:
    """Load key metadata entries from JSON without touching any secret values."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    keys = data.get("keys", [])
    return keys if isinstance(keys, list) else []


def _parse_iso_date(value: Any) -> date | None:
    """Parse an ISO YYYY-MM-DD date string, returning None if invalid."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def key_due_date(entry: Mapping[str, Any]) -> date | None:
    """Rotation or expiry date of one key entry (dates only, never the key)."""
    created_on = _parse_iso_date(entry.get("created_on"))
    rotate_days = entry.get("rotate_after_days", entry.get("rotation_days"))
    if created_on is not None and isinstance(rotate_days, int) and rotate_days > 0:
        return created_on + timedelta(days=rotate_days)
    return _parse_iso_date(entry.get("expires_at"))


def gauge_summary(
    models_config: list[dict[str, Any]],
    key_metadata: list[dict[str, Any]],
    today: date,
    warning_percent: int = 80,
    critical_percent: int = 95,
    key_warning_days: int = 7,
) -> dict[str, Any]:
    """Numbers for the dashboard gauges (step 34, U-014): quota use and key days left.

    Only ids, counts, percentages and dates go in. Never env var names or values.
    """
    quotas = []
    for entry in models_config:
        if entry.get("enabled") is False:
            continue
        quotas.append(
            {
                "model": str(entry.get("id") or "unknown"),
                "provider": str(entry.get("provider") or "unknown"),
                "role": str(entry.get("role") or ""),
                "daily_limit": int(entry.get("daily_limit") or 0),
                "used_percent": entry_usage_percent(entry),
            }
        )
    keys = []
    for entry in key_metadata:
        due = key_due_date(entry)
        rotate_days = entry.get("rotate_after_days", entry.get("rotation_days"))
        keys.append(
            {
                "name": str(entry.get("name") or "unnamed_key"),
                "provider": str(entry.get("provider") or "unknown"),
                "due": due.isoformat() if due else None,
                "days_left": (due - today).days if due else None,
                "rotation_days": rotate_days if isinstance(rotate_days, int) and rotate_days > 0 else None,
            }
        )
    return {
        "quotas": quotas,
        "keys": keys,
        "warning_percent": warning_percent,
        "critical_percent": critical_percent,
        "key_warning_days": key_warning_days,
    }


def check_key_expirations(
    key_metadata: list[dict[str, Any]],
    warning_days: int = 7,
    reference_date: date | None = None,
) -> list[LimitWarning]:
    """Check key metadata for upcoming or overdue rotation/expiration dates.

    Supports either ``created_on`` + ``rotate_after_days`` (or ``rotation_days``)
    or an explicit ``expires_at`` ISO date, evaluated against ``reference_date``
    for deterministic testing.
    """
    today = reference_date if reference_date is not None else date.today()
    warnings: list[LimitWarning] = []

    for entry in key_metadata:
        provider = str(entry.get("provider") or "unknown")
        key_name = str(entry.get("name") or "unnamed_key")

        due_date = key_due_date(entry)
        if due_date is None:
            continue

        days_remaining = (due_date - today).days
        if days_remaining <= 0:
            overdue_text = "due today" if days_remaining == 0 else f"overdue by {abs(days_remaining)} day(s)"
            warnings.append(
                LimitWarning(
                    provider=provider,
                    kind="expiry",
                    severity="critical",
                    message=f"Key '{key_name}' rotation/expiry is {overdue_text}.",
                )
            )
        elif days_remaining <= warning_days:
            warnings.append(
                LimitWarning(
                    provider=provider,
                    kind="expiry",
                    severity="warning",
                    message=f"Key '{key_name}' rotates/expires in {days_remaining} day(s).",
                )
            )

    return warnings


def _default_workflow_get(url: str, timeout_seconds: float) -> Any:
    """Perform a default GitHub Actions workflow status GET request via httpx."""
    return httpx.get(
        url,
        timeout=timeout_seconds,
        headers={"Accept": "application/vnd.github+json"},
    )


def check_android_build_status(
    repo: str,
    workflow_file: str = "android.yml",
    timeout_seconds: float = 5.0,
    http_get: Callable[[str, float], Any] | None = None,
) -> WorkflowStatus:
    """Check latest Android build workflow run status via an injectable HTTP caller."""
    cleaned_repo = repo.strip()
    if not cleaned_repo or "/" not in cleaned_repo or " " in cleaned_repo:
        return WorkflowStatus(
            workflow=workflow_file,
            ok=False,
            conclusion="invalid",
            detail="Repository must be in 'owner/name' format.",
        )

    url = (
        f"https://api.github.com/repos/{cleaned_repo}/actions/workflows/"
        f"{workflow_file}/runs?per_page=1"
    )
    caller = _default_workflow_get if http_get is None else http_get

    try:
        response = caller(url, timeout_seconds)
    except (httpx.TimeoutException, TimeoutError):
        return WorkflowStatus(
            workflow=workflow_file,
            ok=False,
            conclusion="unreachable",
            detail="Workflow status check timed out.",
        )
    except (httpx.RequestError, OSError) as exc:
        return WorkflowStatus(
            workflow=workflow_file,
            ok=False,
            conclusion="unreachable",
            detail=f"Workflow status check failed ({type(exc).__name__}).",
        )

    status_code = getattr(response, "status_code", None)
    if not isinstance(status_code, int) or not (200 <= status_code < 400):
        return WorkflowStatus(
            workflow=workflow_file,
            ok=False,
            conclusion="unknown",
            detail=f"Unexpected HTTP status: {status_code}",
        )

    try:
        payload = response.json()
    except (ValueError, TypeError):
        return WorkflowStatus(
            workflow=workflow_file,
            ok=False,
            conclusion="unknown",
            detail="Invalid JSON in workflow status response.",
        )

    runs = payload.get("workflow_runs") if isinstance(payload, dict) else None
    if not isinstance(runs, list) or not runs:
        return WorkflowStatus(
            workflow=workflow_file,
            ok=False,
            conclusion="unknown",
            detail="No workflow runs found.",
        )

    latest = runs[0] if isinstance(runs[0], dict) else {}
    run_status = str(latest.get("status") or "unknown")
    conclusion = str(latest.get("conclusion") or run_status or "unknown")
    ok = conclusion == "success"
    return WorkflowStatus(
        workflow=workflow_file,
        ok=ok,
        conclusion=conclusion,
        detail=f"Latest run status={run_status}, conclusion={conclusion}",
    )
