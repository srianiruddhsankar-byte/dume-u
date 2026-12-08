"""DUM-E Self Health (U-008, U-011).

Verifies DUM-E's own runtime health, configuration integrity, environment
variable presence, outbound HTTPS reachability, and weekly reliability scores
deterministically without AI at runtime.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml

REQUIRED_CONFIG_FILES: tuple[tuple[str, Literal["yaml", "json"]], ...] = (
    ("config.yaml", "yaml"),
    ("bridge/models.json", "json"),
    ("bridge/key_metadata.json", "json"),
)


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single deterministic self-health check."""

    name: str
    ok: bool
    detail: str = ""


@dataclass
class SelfHealthReport:
    """Summary of DUM-E's own operational health and reliability."""

    healthy: bool
    checks_passed: int
    checks_total: int
    weekly_score_percent: float | None = None
    notes: str = ""
    checks: list[CheckResult] = field(default_factory=list)


def validate_config_file(
    path: Path,
    file_format: Literal["yaml", "json"],
) -> CheckResult:
    """Validate that a single YAML or JSON config file exists and parses cleanly."""
    name = path.as_posix()
    if not path.is_file():
        return CheckResult(name=name, ok=False, detail=f"Missing file: {path.name}")

    try:
        raw_text = path.read_text(encoding="utf-8")
        if file_format == "yaml":
            parsed = yaml.safe_load(raw_text)
        else:
            parsed = json.loads(raw_text)
    except (OSError, yaml.YAMLError, json.JSONDecodeError):
        return CheckResult(
            name=name,
            ok=False,
            detail=f"Invalid {file_format.upper()} in {path.name}",
        )

    if not isinstance(parsed, dict):
        return CheckResult(
            name=name,
            ok=False,
            detail=f"Expected mapping/object in {path.name}",
        )

    return CheckResult(name=name, ok=True, detail="OK")


def validate_required_configs(base_dir: Path | str = Path(".")) -> list[CheckResult]:
    """Validate config.yaml, bridge/models.json, and bridge/key_metadata.json."""
    root = Path(base_dir)
    return [
        validate_config_file(root / rel_path, file_format)
        for rel_path, file_format in REQUIRED_CONFIG_FILES
    ]


def check_required_env_vars(
    required_names: Sequence[str],
    environ: Mapping[str, str] | None = None,
) -> dict[str, bool]:
    """Check presence of required environment variable names without reading values."""
    env = os.environ if environ is None else environ
    return {name: bool(env.get(name)) for name in required_names}


def get_missing_env_vars(
    required_names: Sequence[str],
    environ: Mapping[str, str] | None = None,
) -> list[str]:
    """Return the subset of required environment variable names that are missing."""
    status = check_required_env_vars(required_names, environ=environ)
    return [name for name, present in status.items() if not present]


def _default_http_get(url: str, timeout_seconds: float) -> Any:
    """Perform a default HTTPS GET request using httpx."""
    return httpx.get(url, timeout=timeout_seconds, follow_redirects=False)


def check_https_reachability(
    url: str = "https://1.1.1.1",
    timeout_seconds: float = 5.0,
    http_get: Callable[[str, float], Any] | None = None,
) -> CheckResult:
    """Check outbound HTTPS reachability using a pluggable HTTP caller."""
    if not url.startswith("https://"):
        return CheckResult(
            name="https_reachability",
            ok=False,
            detail="Reachability URL must use HTTPS.",
        )

    caller = _default_http_get if http_get is None else http_get
    try:
        response = caller(url, timeout_seconds)
    except (httpx.TimeoutException, TimeoutError):
        return CheckResult(
            name="https_reachability",
            ok=False,
            detail="HTTPS reachability check timed out.",
        )
    except (httpx.RequestError, OSError) as exc:
        return CheckResult(
            name="https_reachability",
            ok=False,
            detail=f"HTTPS reachability failed ({type(exc).__name__}).",
        )

    status_code = getattr(response, "status_code", None)
    if not isinstance(status_code, int) or not (200 <= status_code < 400):
        return CheckResult(
            name="https_reachability",
            ok=False,
            detail=f"Unexpected HTTP status: {status_code}",
        )

    return CheckResult(
        name="https_reachability",
        ok=True,
        detail=f"HTTP {status_code}",
    )


def compute_weekly_health_score(passed: int, total: int) -> float:
    """Compute a percentage reliability score from passed and total checks."""
    if total <= 0 or passed <= 0:
        return 0.0
    score = (passed / total) * 100.0
    return round(min(score, 100.0), 2)


def check_self_health(
    base_dir: Path | str = Path("."),
    required_env_vars: Sequence[str] = (),
    reachability_url: str = "https://1.1.1.1",
    timeout_seconds: float = 5.0,
    http_get: Callable[[str, float], Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> SelfHealthReport:
    """Run deterministic self-health checks for configs, env vars, and HTTPS."""
    checks: list[CheckResult] = validate_required_configs(base_dir)

    if required_env_vars:
        missing = get_missing_env_vars(required_env_vars, environ=environ)
        if missing:
            checks.append(
                CheckResult(
                    name="env_vars",
                    ok=False,
                    detail=f"Missing env vars: {', '.join(missing)}",
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="env_vars",
                    ok=True,
                    detail="All required env vars present",
                )
            )

    checks.append(
        check_https_reachability(
            url=reachability_url,
            timeout_seconds=timeout_seconds,
            http_get=http_get,
        )
    )

    checks_total = len(checks)
    checks_passed = sum(1 for check in checks if check.ok)
    healthy = checks_passed == checks_total and checks_total > 0
    weekly_score = compute_weekly_health_score(checks_passed, checks_total)

    failed_notes = [f"{check.name}: {check.detail}" for check in checks if not check.ok]
    notes = "All self-health checks passed." if healthy else "; ".join(failed_notes)

    return SelfHealthReport(
        healthy=healthy,
        checks_passed=checks_passed,
        checks_total=checks_total,
        weekly_score_percent=weekly_score,
        notes=notes,
        checks=checks,
    )
