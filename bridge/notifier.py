"""Bridge Notifier (step 36, U-016, U-018).

Sends Web Push alerts straight to the installed dashboard app (P-006), never
through Jarvis, so DUM-E and U can still warn Sir when Jarvis is down.

What gets an alert:
- a check goes from pass to fail (broken), and recovery once all is green again;
- the same check alerts at most once every 6 hours, so a flapping check stays quiet;
- one daily check-in (first patrol after 08:00 IST);
- each new U suggestion (suggestions only: nothing runs until Sir approves).

Keys and device codes come only from the ``VAPID_PRIVATE_KEY`` and
``WEB_PUSH_SUBSCRIPTIONS`` secrets. If either is missing, nothing is sent and
nothing changes. A failed send never breaks the patrol and never prints a key
or a device address.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from dume.sanitize import sanitize

IST = timezone(timedelta(hours=5, minutes=30))
COOLDOWN_HOURS = 6
CHECKIN_HOUR_IST = 8
STATE_PATH = "logs/notify_state.json"
SUGGESTIONS_PATH = "updates/u_suggestions.json"
PUSH_TTL_SECONDS = 12 * 3600

# Plain names for the checks in latest_status.json.
CHECK_NAMES = {
    "api_reachable": "Jarvis reachable",
    "cleanup": "Test cleanup",
    "reminders": "Reminders",
    "calendar": "Calendar",
    "notes": "Notes",
    "quick_qa": "Quick Q&A",
    "android_build": "Android build",
    "limits": "Limits and keys",
    "dume_self": "DUM-E itself",
}

Sender = Callable[[Mapping[str, Any], str, str, Mapping[str, str]], Any]


@dataclass(frozen=True)
class Alert:
    title: str
    body: str
    page: str = "#home"
    tag: str = "dume"

    def payload(self) -> str:
        data = sanitize({"title": self.title, "body": self.body, "page": self.page, "tag": self.tag})
        data["title"], data["body"] = data["title"][:80], data["body"][:300]
        return json.dumps(data)


def load_subscriptions(raw: str | None) -> list[dict[str, Any]]:
    """Device codes from the secret: a JSON list, one code, or several codes pasted one after another."""
    text = (raw or "").strip()
    found: list[Any] = []
    decoder = json.JSONDecoder()
    pos = 0
    while pos < len(text):
        if text[pos] in " \t\r\n,":
            pos += 1
            continue
        try:
            value, pos = decoder.raw_decode(text, pos)
        except ValueError:
            break
        found.extend(value if isinstance(value, list) else [value])
    subs = []
    for sub in found:
        if not isinstance(sub, Mapping):
            continue
        keys = sub.get("keys")
        endpoint = str(sub.get("endpoint") or "")
        if endpoint.startswith("https://") and isinstance(keys, Mapping) and keys.get("p256dh") and keys.get("auth"):
            subs.append({"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}})
    return subs


def push_ready(environ: Mapping[str, str]) -> bool:
    """True once Sir has added the private key and at least one device code."""
    return bool(environ.get("VAPID_PRIVATE_KEY")) and bool(load_subscriptions(environ.get("WEB_PUSH_SUBSCRIPTIONS")))


def _webpush_sender(sub: Mapping[str, Any], payload: str, private_key: str, claims: Mapping[str, str]) -> Any:
    from pywebpush import webpush  # imported here so tests and dry runs need no network library

    return webpush(
        dict(sub), data=payload, vapid_private_key=private_key, vapid_claims=dict(claims),
        ttl=PUSH_TTL_SECONDS, timeout=10,
    )


def _subject(environ: Mapping[str, str]) -> str:
    if environ.get("VAPID_SUBJECT"):
        return environ["VAPID_SUBJECT"]
    repo = environ.get("GITHUB_REPOSITORY")
    return f"https://github.com/{repo}" if repo else "https://github.com"


def send_alert(alert: Alert, environ: Mapping[str, str], sender: Sender | None = None) -> int:
    """Send one alert to every device. Returns how many devices took it."""
    key = environ.get("VAPID_PRIVATE_KEY") or ""
    subs = load_subscriptions(environ.get("WEB_PUSH_SUBSCRIPTIONS"))
    if not key or not subs:
        return 0
    send = sender or _webpush_sender
    claims = {"sub": _subject(environ)}
    payload = alert.payload()
    sent = 0
    for number, sub in enumerate(subs, start=1):
        try:
            send(sub, payload, key, claims)
            sent += 1
        except Exception as exc:  # one bad device must not stop the others
            print(f"Push to device {number} failed ({type(exc).__name__}).")
    return sent


def failing_checks(status: Mapping[str, Any]) -> list[str]:
    """Names of the checks that failed in a latest_status.json, DUM-E itself included."""
    checks = status.get("checks") or {}
    failed = [name for name, check in checks.items() if isinstance(check, Mapping) and not check.get("ok")]
    if not (status.get("dume_heartbeat") or {}).get("dume_self_ok", True):
        failed.append("dume_self")
    return sorted(failed)


def _nice(name: str) -> str:
    return CHECK_NAMES.get(name, name.replace("_", " ").capitalize())


def _due(last: str | None, now: datetime, hours: float = COOLDOWN_HOURS) -> bool:
    if not last:
        return True
    try:
        return now - datetime.fromisoformat(last) >= timedelta(hours=hours)
    except ValueError:
        return True


def _suggestion_id(suggestion: Mapping[str, Any]) -> str:
    text = f"{suggestion.get('kind', '')}|{suggestion.get('text', '')}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def plan_alerts(
    status: Mapping[str, Any],
    state: Mapping[str, Any],
    now: datetime,
    suggestions: Iterable[Mapping[str, Any]] = (),
    cooldown_hours: float = COOLDOWN_HOURS,
    checkin_hour: int = CHECKIN_HOUR_IST,
) -> tuple[list[Alert], dict[str, Any]]:
    """Decide which alerts one patrol should send. Returns the alerts and the new state."""
    last_sent = dict(state.get("last_sent") or {})
    alerted = set(state.get("alerted") or [])  # checks Sir was told are broken
    seen = list(state.get("seen_suggestions") or [])
    stamp = now.isoformat(timespec="seconds")
    overall = str(status.get("overall_status") or "RED")
    failed = failing_checks(status)
    checks = status.get("checks") or {}
    alerts: list[Alert] = []

    # Broken: a check that newly fails, unless it already alerted in the last 6 hours.
    new = [n for n in failed if n not in alerted and _due(last_sent.get(f"fail:{n}"), now, cooldown_hours)]
    if new:
        lines = []
        for name in new:
            detail = str((checks.get(name) or {}).get("detail") or "").strip()
            lines.append(f"{_nice(name)} failed" + (f": {detail}" if detail else "."))
            last_sent[f"fail:{name}"] = stamp
            alerted.add(name)
        title = "DUM-E: something is broken" if overall == "RED" else "DUM-E: something needs a look"
        alerts.append(Alert(title, " ".join(lines), page="#dume", tag="dume-fail"))

    # Recovery: a check Sir heard was broken passes again.
    recovered = sorted(alerted - set(failed))
    if recovered:
        fixed = ", ".join(_nice(n) for n in recovered)
        title = "DUM-E: all green again" if overall == "GREEN" else "DUM-E: partly fixed"
        alerts.append(Alert(title, f"Working again: {fixed}.", page="#home", tag="dume-fail"))
        alerted -= set(recovered)

    # Daily check-in: first patrol on or after 08:00 IST each day.
    local = now.astimezone(IST)
    today = local.date().isoformat()
    if local.hour >= checkin_hour and state.get("last_checkin") != today:
        pct = status.get("weekly_reliability_pct")
        health = f" Health this week: {round(float(pct))}%." if isinstance(pct, (int, float)) else ""
        line = str(status.get("morning_line") or "").strip()
        body = (line or {"GREEN": "All systems green.", "AMBER": "Something needs a look.",
                         "RED": "Something is broken."}.get(overall, "Status unknown.")) + health
        alerts.append(Alert("DUM-E daily check-in", body, page="#home", tag="dume-checkin"))
        checkin = today
    else:
        checkin = state.get("last_checkin")

    # U suggestions: each new one once. Nothing runs until Sir approves.
    fresh = []
    for sug in suggestions:
        sid = _suggestion_id(sug)
        if sid not in seen and str(sug.get("text") or "").strip():
            fresh.append(str(sug["text"]).strip())
            seen.append(sid)
    if fresh:
        more = f" (+{len(fresh) - 1} more)" if len(fresh) > 1 else ""
        alerts.append(Alert("U has a suggestion", f"{fresh[0]}{more} Nothing runs until you approve.",
                            page="#u", tag="u-suggestion"))

    new_state = {
        "last_sent": last_sent,
        "alerted": sorted(alerted),
        "last_checkin": checkin,
        "seen_suggestions": seen[-200:],
        "updated_at": stamp,
    }
    return alerts, new_state


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def notify_after_patrol(
    out_dir: Path | str,
    environ: Mapping[str, str],
    now: datetime,
    sender: Sender | None = None,
) -> int:
    """Read the fresh latest_status.json, send what is due, save the state. Returns alerts sent."""
    if not push_ready(environ):
        print("Push alerts not set up yet (VAPID_PRIVATE_KEY or WEB_PUSH_SUBSCRIPTIONS missing).")
        return 0
    out = Path(out_dir)
    status = _read_json(out / "latest_status.json")
    state_path = out / STATE_PATH
    suggestions = _read_json(out / SUGGESTIONS_PATH).get("suggestions") or []
    alerts, new_state = plan_alerts(status, _read_json(state_path), now, suggestions=suggestions)
    delivered = sum(1 for alert in alerts if send_alert(alert, environ, sender) > 0)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(sanitize(new_state), indent=2) + "\n", encoding="utf-8")
    print(f"Push alerts: {delivered} of {len(alerts)} sent.")
    return delivered
