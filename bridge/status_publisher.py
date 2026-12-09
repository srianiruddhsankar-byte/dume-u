"""Bridge Status Publisher (U-002, U-009, step 12).

Turns one DUM-E run into three sanitized files:
- ``latest_status.json``: the current state (blueprint schema), read by the dashboard.
- ``logs/dume_runs.jsonl``: one line per run (time, pass/fail, latency numbers).
- ``reports/dume/<time>.md``: a short plain-English run report.

Everything goes through ``dume.sanitize.sanitize()`` before it is written.
"""

from collections.abc import Iterable, Mapping
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

from dume.sanitize import sanitize

IST = timezone(timedelta(hours=5, minutes=30))
HEARTBEAT_GRACE_HOURS = 4.5

# Inspector target name -> key in latest_status.json "checks".
CHECK_KEYS = {
    "reachability": "api_reachable",
    "test-cleanup": "cleanup",
    "reminders-crud": "reminders",
    "calendar-crud": "calendar",
    "notes-crud": "notes",
    "quick-qa": "quick_qa",
    "android-build": "android_build",
}
CRITICAL_CHECKS = frozenset({"api_reachable"})


def _as_dict(result: Any) -> dict[str, Any]:
    if is_dataclass(result) and not isinstance(result, type):
        return asdict(result)
    if isinstance(result, Mapping):
        return dict(result)
    raise TypeError("Each result must be a dataclass or mapping.")


def _check_entry(result: Mapping[str, Any]) -> dict[str, Any]:
    entry: dict[str, Any] = {"ok": bool(result.get("ok"))}
    latency = result.get("latency_ms")
    if isinstance(latency, (int, float)):
        entry["latency_ms"] = round(float(latency))
    if not entry["ok"] and result.get("detail"):
        entry["detail"] = str(result["detail"])
    return entry


def overall_status(checks: Mapping[str, Mapping[str, Any]], self_ok: bool) -> str:
    """GREEN if all pass, RED if DUM-E or Jarvis reachability is down, else AMBER."""
    failed = {name for name, check in checks.items() if not check.get("ok")}
    if not self_ok or failed & CRITICAL_CHECKS:
        return "RED"
    return "AMBER" if failed else "GREEN"


def morning_line(status: str, checks: Mapping[str, Mapping[str, Any]]) -> str:
    if status == "GREEN":
        return "All systems green, Sir."
    failed = sorted(name for name, check in checks.items() if not check.get("ok"))
    if not failed:
        return "DUM-E itself needs a look, Sir."
    return f"Problem with {', '.join(failed).replace('_', ' ')}, Sir. U is on it."


def build_status(
    results: Iterable[Any],
    now: datetime,
    self_ok: bool = True,
    limits: Mapping[str, Any] | None = None,
    weekly_reliability_pct: float | None = None,
    last_week_reliability_pct: float | None = None,
) -> dict[str, Any]:
    """Build the sanitized latest_status.json content for one run."""
    now_ist = now.astimezone(IST)
    checks: dict[str, dict[str, Any]] = {}
    for raw in results:
        result = _as_dict(raw)
        target = str(result.get("target") or "unknown")
        checks[CHECK_KEYS.get(target, target.replace("-", "_"))] = _check_entry(result)

    status = overall_status(checks, self_ok)
    payload: dict[str, Any] = {
        "dume_heartbeat": {
            "last_run_at": now_ist.isoformat(timespec="seconds"),
            "dume_self_ok": bool(self_ok),
            "next_expected_before": (
                now_ist + timedelta(hours=HEARTBEAT_GRACE_HOURS)
            ).isoformat(timespec="seconds"),
        },
        "overall_status": status,
        "morning_line": morning_line(status, checks),
        "weekly_reliability_pct": weekly_reliability_pct,
        "last_week_reliability_pct": last_week_reliability_pct,
        "checks": checks,
    }
    if limits:
        payload["limits"] = dict(limits)
    return sanitize(payload)


def render_report(status: Mapping[str, Any]) -> str:
    """Plain-English markdown report for one run."""
    beat = status["dume_heartbeat"]
    lines = [
        f"# DUM-E run {beat['last_run_at']}",
        "",
        f"**Overall: {status['overall_status']}** · {status['morning_line']}",
        f"DUM-E self check: {'OK' if beat['dume_self_ok'] else 'FAILED'}",
        "",
        "| Check | Result | Time (ms) | Note |",
        "|---|---|---|---|",
    ]
    for name, check in status["checks"].items():
        result = "PASS" if check["ok"] else "FAIL"
        latency = check.get("latency_ms", "")
        note = check.get("detail", "")
        lines.append(f"| {name.replace('_', ' ')} | {result} | {latency} | {note} |")
    return "\n".join(lines) + "\n"


def publish_status_report(
    results: Iterable[Any],
    base_dir: Path | str = Path("."),
    now: datetime | None = None,
    self_ok: bool = True,
    limits: Mapping[str, Any] | None = None,
) -> dict[str, Path]:
    """Write latest_status.json, append the run log and save a run report."""
    root = Path(base_dir)
    moment = now or datetime.now(timezone.utc)
    status = build_status(results, moment, self_ok=self_ok, limits=limits)

    root.mkdir(parents=True, exist_ok=True)
    status_path = root / "latest_status.json"
    status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")

    log_path = root / "logs" / "dume_runs.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_line = {
        "run_at": status["dume_heartbeat"]["last_run_at"],
        "overall_status": status["overall_status"],
        "dume_self_ok": status["dume_heartbeat"]["dume_self_ok"],
        "checks": {
            name: {k: v for k, v in check.items() if k in ("ok", "latency_ms")}
            for name, check in status["checks"].items()
        },
    }
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(sanitize(log_line), sort_keys=True) + "\n")

    report_dir = root / "reports" / "dume"
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = moment.astimezone(IST).strftime("%Y-%m-%d_%H%M")
    report_path = report_dir / f"{stamp}.md"
    report_path.write_text(render_report(status), encoding="utf-8")

    return {"status": status_path, "log": log_path, "report": report_path}


def publish_weekly_changelog(
    summary: str,
    output_dir: Path = Path("updates"),
) -> Path:
    """Write a weekly plain-English changelog entry (step 32)."""
    raise NotImplementedError("Weekly changelog publishing not implemented yet.")
