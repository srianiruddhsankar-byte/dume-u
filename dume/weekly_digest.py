"""Weekly health score and 30-day cleanup (step 15, U-011).

Runs at the end of every patrol (cheap, no extra schedule):
- score = share of passed checks in the last 7 days, and the 7 days before;
- writes ``updates/weekly_health.json``;
- drops run-log lines and run reports older than the retention window.
"""

from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Any

from dume.self_health import compute_weekly_health_score

REPORT_DIRS = ("reports/dume", "reports/u")


def _parse_time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _read_runs(log_path: Path) -> list[dict[str, Any]]:
    if not log_path.is_file():
        return []
    runs = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and _parse_time(entry.get("run_at")) is not None:
            runs.append(entry)
    return runs


def _score(runs: list[dict[str, Any]], start: datetime, end: datetime) -> float | None:
    passed = total = 0
    for run in runs:
        when = _parse_time(run["run_at"])
        if when is None or not (start <= when < end):
            continue
        for check in (run.get("checks") or {}).values():
            total += 1
            passed += 1 if isinstance(check, dict) and check.get("ok") else 0
    return compute_weekly_health_score(passed, total) if total else None


def update_weekly_health(base_dir: Path | str, now: datetime) -> dict[str, Any]:
    """Compute this week's and last week's score and save them."""
    root = Path(base_dir)
    runs = _read_runs(root / "logs" / "dume_runs.jsonl")
    week = timedelta(days=7)
    end = now + timedelta(seconds=1)
    health = {
        "updated_at": now.isoformat(timespec="seconds"),
        "weekly_reliability_pct": _score(runs, end - week, end),
        "last_week_reliability_pct": _score(runs, end - 2 * week, end - week),
    }
    out = root / "updates" / "weekly_health.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(health, indent=2) + "\n", encoding="utf-8")
    return health


def prune_old_files(base_dir: Path | str, now: datetime, keep_days: int = 30) -> int:
    """Remove run-log lines and reports older than ``keep_days``. Returns items removed."""
    root = Path(base_dir)
    cutoff = now - timedelta(days=keep_days)
    removed = 0

    log_path = root / "logs" / "dume_runs.jsonl"
    if log_path.is_file():
        lines = log_path.read_text(encoding="utf-8").splitlines()
        kept = []
        for line in lines:
            try:
                when = _parse_time(json.loads(line).get("run_at"))
            except (ValueError, AttributeError):
                when = None
            if when is not None and when < cutoff:
                removed += 1
            else:
                kept.append(line)
        log_path.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")

    for folder in REPORT_DIRS:
        for report in (root / folder).glob("*.md"):
            try:
                stamp = datetime.strptime(report.stem, "%Y-%m-%d_%H%M").replace(tzinfo=now.tzinfo)
            except ValueError:
                continue
            if stamp < cutoff:
                report.unlink()
                removed += 1
    return removed
