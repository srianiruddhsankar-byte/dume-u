"""DUM-E watchdog (step 14, P-001).

Checks that the last patrol is recent. Exit code 1 (so GitHub emails Sir)
if ``latest_status.json`` is missing, unreadable or older than the grace window.
Run with ``python -m dume.watchdog <path to latest_status.json>``.

P-015: GitHub drops many scheduled runs, so the watchdog also says when a patrol
is due (``due=true`` in ``$GITHUB_OUTPUT``) and the workflow starts one itself.
A free outside cron starts the watchdog every hour, so this no longer depends on
GitHub's schedule.
"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys

GRACE_HOURS = 4.5
DUE_HOURS = 3.5  # patrol every 4 h; the hourly watchdog starts one once it is this old


def _last_run(path: Path) -> datetime | None:
    try:
        status = json.loads(path.read_text(encoding="utf-8"))
        return datetime.fromisoformat(status["dume_heartbeat"]["last_run_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def patrol_due(status_path: Path | str, now: datetime | None = None) -> bool:
    """True if a new patrol should start now (last one is old, or no status yet)."""
    last_run = _last_run(Path(status_path))
    if last_run is None:
        return True
    moment = now or datetime.now(timezone.utc)
    return moment - last_run >= timedelta(hours=DUE_HOURS)


def check_heartbeat(status_path: Path | str, now: datetime | None = None) -> tuple[bool, str]:
    """Return (ok, plain message) for the patrol heartbeat."""
    moment = now or datetime.now(timezone.utc)
    last_run = _last_run(Path(status_path))
    if last_run is None:
        return False, "No readable DUM-E status found. Patrol may never have run."
    age = moment - last_run
    hours = round(age.total_seconds() / 3600, 1)
    if age > timedelta(hours=GRACE_HOURS):
        return False, f"DUM-E last ran {hours} h ago (limit {GRACE_HOURS} h). Patrol looks stalled."
    return True, f"DUM-E heartbeat OK (last run {hours} h ago)."


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "latest_status.json"
    ok, message = check_heartbeat(path)
    due = patrol_due(path)
    print(message + (" Patrol is due: starting one." if due else ""))
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"due={'true' if due else 'false'}\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
