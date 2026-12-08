"""DUM-E watchdog (step 14, P-001).

Checks that the last patrol is recent. Exit code 1 (so GitHub emails Sir)
if ``latest_status.json`` is missing, unreadable or older than the grace window.
Run with ``python -m dume.watchdog <path to latest_status.json>``.
"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

GRACE_HOURS = 4.5


def check_heartbeat(status_path: Path | str, now: datetime | None = None) -> tuple[bool, str]:
    """Return (ok, plain message) for the patrol heartbeat."""
    path = Path(status_path)
    moment = now or datetime.now(timezone.utc)
    try:
        status = json.loads(path.read_text(encoding="utf-8"))
        last_run = datetime.fromisoformat(status["dume_heartbeat"]["last_run_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return False, "No readable DUM-E status found. Patrol may never have run."
    age = moment - last_run
    hours = round(age.total_seconds() / 3600, 1)
    if age > timedelta(hours=GRACE_HOURS):
        return False, f"DUM-E last ran {hours} h ago (limit {GRACE_HOURS} h). Patrol looks stalled."
    return True, f"DUM-E heartbeat OK (last run {hours} h ago)."


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "latest_status.json"
    ok, message = check_heartbeat(path)
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
