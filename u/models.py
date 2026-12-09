"""Free-model order for U (step 23, U-006).

Reads ``bridge/models.json`` and picks which free model to use for a job.
Jarvis only accepts models on its own allowlist, so a model that is not on
the allowlist is never picked. Model names in the file are placeholders until
real ones are chosen (P-008).
"""

from collections.abc import Iterable, Mapping
import json
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = ("id", "provider", "role", "priority", "enabled", "daily_limit")
ROLES = ("coder", "reviewer", "fallback")


def load_models(path: Path | str = "bridge/models.json") -> list[dict[str, Any]]:
    """Load and validate the model list. Raises ValueError on a bad file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("models.json could not be read.") from exc
    models = data.get("models") if isinstance(data, Mapping) else None
    if not isinstance(models, list) or not models:
        raise ValueError("models.json needs a non-empty 'models' list.")
    seen: set[str] = set()
    for model in models:
        missing = [f for f in REQUIRED_FIELDS if f not in model]
        if missing:
            raise ValueError(f"Model entry missing {', '.join(missing)}.")
        if model["role"] not in ROLES:
            raise ValueError(f"Unknown role {model['role']!r}.")
        if model["id"] in seen:
            raise ValueError(f"Duplicate model id {model['id']!r}.")
        seen.add(model["id"])
    return models


def pick_model(
    models: Iterable[Mapping[str, Any]],
    role: str,
    allowlist: Iterable[str] | None = None,
    exclude: Iterable[str] = (),
    used_today: Mapping[str, int] | None = None,
) -> dict[str, Any] | None:
    """Best free model for ``role``, or None.

    Order: roles are tried in the given role first, then the fallback role.
    Skips disabled models, ones in ``exclude``, ones off the allowlist and
    ones that already used up their daily limit. Lower priority number wins.
    """
    allowed = None if allowlist is None else set(allowlist)
    skip = set(exclude)
    used = used_today or {}
    pool = [
        dict(m)
        for m in models
        if m.get("enabled")
        and m["id"] not in skip
        and (allowed is None or m["id"] in allowed)
        and used.get(m["id"], 0) < int(m["daily_limit"])
    ]
    for wanted in (role, "fallback"):
        matches = sorted((m for m in pool if m["role"] == wanted), key=lambda m: m["priority"])
        if matches:
            return matches[0]
    return None
