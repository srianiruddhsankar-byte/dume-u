"""U Safe Rules (U-006, U-007, U-013).

Defines allowlisted, low-risk auto-fixes (e.g., switching to a backup free
model, retrying a failed reminder, or restarting a local helper) and enforces
cooldowns. Larger issues are escalated instead of auto-applied.
"""

from dataclasses import dataclass
from typing import Literal

SafeAction = Literal[
    "switch_backup_model",
    "retry_failed_reminder",
    "restart_helper",
    "escalate",
]


@dataclass
class SafeRuleDecision:
    """Decision on whether an issue can be auto-fixed safely."""

    allowed: bool
    action: SafeAction
    reason: str


def evaluate_safe_action(issue_type: str, cooldown_active: bool = False) -> SafeRuleDecision:
    """Determine whether an issue matches a safe auto-fix rule."""
    if cooldown_active:
        return SafeRuleDecision(
            allowed=False,
            action="escalate",
            reason="Auto-fix cooldown is active.",
        )
    raise NotImplementedError("Safe rule evaluation not implemented yet.")
