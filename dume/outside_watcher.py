"""Outside watcher ping (step 37, P-001).

DUM-E's own watchdog runs on GitHub, so it cannot notice GitHub itself
stopping. A free outside service (Healthchecks.io) waits for a ping after
every patrol. If no ping arrives in time, that service emails Sir.

The ping is sent only when ``latest_status.json`` is fresh (same rule as the
watchdog), so a stalled patrol stays silent and the outside service alerts.
The ping URL lives only in the ``DUME_HEARTBEAT_URL`` secret and is never
printed. The ping is a plain GET with no data. No AI, nothing touches Jarvis.
Run with ``python -m dume.outside_watcher <path to latest_status.json>``.
"""

from collections.abc import Callable, Mapping
from datetime import datetime
import os
from pathlib import Path
import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from dume.watchdog import check_heartbeat

URL_ENV = "DUME_HEARTBEAT_URL"
ALLOWED_HOSTS = ("hc-ping.com",)
TIMEOUT_SECONDS = 10


def _default_get(url: str) -> int:
    request = Request(url, headers={"User-Agent": "dume-watcher"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - https only, host checked
        return int(response.status)


def valid_ping_url(url: str) -> bool:
    """Only https links to the known ping host are allowed."""
    parts = urlparse(url.strip())
    return parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS and len(parts.path) > 1


def send_ping(
    status_path: Path | str,
    environ: Mapping[str, str] | None = None,
    now: datetime | None = None,
    http_get: Callable[[str], int] | None = None,
) -> tuple[str, str]:
    """Ping the outside watcher if DUM-E's status is fresh.

    Returns (result, plain message). result is one of:
    ``sent``, ``skipped`` (no secret yet), ``stale`` (not pinged on purpose),
    ``bad_url`` or ``failed``.
    """
    env = os.environ if environ is None else environ
    url = (env.get(URL_ENV) or "").strip()
    if not url:
        return "skipped", "Outside watcher not set up yet (no DUME_HEARTBEAT_URL secret)."
    if not valid_ping_url(url):
        return "bad_url", "Outside watcher link is not a https://hc-ping.com/ link. Not pinged."
    fresh, detail = check_heartbeat(status_path, now=now)
    if not fresh:
        return "stale", f"Not pinging the outside watcher: {detail}"
    try:
        code = (http_get or _default_get)(url)
    except Exception as exc:  # network trouble must never break the patrol
        return "failed", f"Outside watcher ping failed ({type(exc).__name__})."
    if 200 <= code < 300:
        return "sent", "Outside watcher pinged."
    return "failed", f"Outside watcher ping got HTTP {code}."


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "latest_status.json"
    _, message = send_ping(path)
    print(message)
    # Always 0: if the ping is missed, the outside service itself raises the alarm.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
