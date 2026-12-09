"""U limit guard (step 25, U-006, U-014).

Moves work to the next free model BEFORE a daily limit is hit, so Sir never
hears "ask me in a minute". Pure decisions: it reads usage counts and the
model list and says what to move; it changes nothing itself.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from u.models import ROLES, pick_model


@dataclass(frozen=True)
class LimitMove:
    """Advice to move a role from one model to another."""

    role: str
    from_model: str
    to_model: str | None  # None = nothing safe to move to
    used_percent: float
    reason: str


def used_percent(model: Mapping[str, Any], used_today: Mapping[str, int]) -> float:
    limit = max(int(model.get("daily_limit") or 0), 1)
    return round(100.0 * used_today.get(model["id"], 0) / limit, 1)


def plan_moves(
    models: Iterable[Mapping[str, Any]],
    used_today: Mapping[str, int],
    warn_percent: float = 80.0,
    allowlist: Iterable[str] | None = None,
) -> list[LimitMove]:
    """For each role, if its current best model is at/over ``warn_percent``, advise a move."""
    models = list(models)
    moves: list[LimitMove] = []
    for role in ROLES:
        current = pick_model(models, role, allowlist=allowlist, used_today=used_today)
        if current is None or current["role"] != role:
            continue  # nothing in this role, or already on the fallback
        pct = used_percent(current, used_today)
        if pct < warn_percent:
            continue
        busy = [m["id"] for m in models if used_percent(m, used_today) >= warn_percent]
        target = pick_model(models, role, allowlist=allowlist, exclude=busy, used_today=used_today)
        moves.append(
            LimitMove(
                role=role,
                from_model=current["id"],
                to_model=target["id"] if target else None,
                used_percent=pct,
                reason=f"{current['id']} is at {pct}% of its daily limit.",
            )
        )
    return moves
