"""U Safe Rules (step 24, U-006, U-007, U-013).

Decides whether an issue matches a small allowlist of low-risk fixes
(switch to a backup model, retry a failed reminder, restart the helper).
Anything else is escalated for Claude. This only DECIDES: it changes nothing
itself, and it never touches code. Two guards come first:

1. kill switch (``paused``) blocks every auto-fix;
2. a cooldown per issue stops U fixing the same thing again and again.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from u.models import pick_model
from u.safety import is_paused

SafeAction = Literal[
    "switch_backup_model",
    "retry_failed_reminder",
    "restart_helper",
    "escalate",
]

# issue type -> the one safe action allowed for it
SAFE_RULES: dict[str, SafeAction] = {
    "model_rate_limited": "switch_backup_model",
    "model_slow": "switch_backup_model",
    "model_down": "switch_backup_model",
    "reminder_failed": "retry_failed_reminder",
    "helper_down": "restart_helper",
}


@dataclass
class SafeRuleDecision:
    """Decision on whether an issue can be auto-fixed safely."""

    allowed: bool
    action: SafeAction
    reason: str
    model_id: str | None = None  # set for switch_backup_model


def cooldown_active(
    issue_key: str,
    log_rows: Iterable[Mapping[str, Any]],
    cooldown_seconds: int,
    now: datetime | None = None,
) -> bool:
    """True if U already acted on ``issue_key`` within the cooldown window."""
    moment = now or datetime.now(timezone.utc)
    window = timedelta(seconds=cooldown_seconds)
    for row in log_rows:
        if row.get("issue") != issue_key or row.get("outcome") not in ("done", "failed"):
            continue
        try:
            when = datetime.fromisoformat(str(row["at"]))
        except (KeyError, ValueError):
            continue
        if timedelta(0) <= moment - when < window:
            return True
    return False


def evaluate_safe_action(
    issue_type: str,
    cooldown_active: bool = False,
    config: Mapping[str, Any] | None = None,
    models: Iterable[Mapping[str, Any]] = (),
    failing_model: str | None = None,
    allowlist: Iterable[str] | None = None,
    used_today: Mapping[str, int] | None = None,
) -> SafeRuleDecision:
    """Determine whether an issue matches a safe auto-fix rule."""
    if config is not None and is_paused(config):
        return SafeRuleDecision(False, "escalate", "Kill switch is on; U does nothing.")
    if cooldown_active:
        return SafeRuleDecision(False, "escalate", "Auto-fix cooldown is active.")
    action = SAFE_RULES.get(issue_type)
    if action is None:
        return SafeRuleDecision(False, "escalate", f"No safe rule for {issue_type!r}; hand to Claude.")
    if action == "switch_backup_model":
        backup = pick_model(
            models,
            "fallback",
            allowlist=allowlist,
            exclude=[failing_model] if failing_model else [],
            used_today=used_today,
        )
        if backup is None:
            return SafeRuleDecision(False, "escalate", "No backup model is available.")
        return SafeRuleDecision(True, action, f"Switch to {backup['id']}.", model_id=backup["id"])
    return SafeRuleDecision(True, action, f"Safe rule matched: {issue_type}.")
