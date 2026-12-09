"""U safety rails (step 19, U-001, U-007).

Two rules every U job must pass before it does anything:

1. Kill switch: ``paused: true`` in config.yaml stops all U jobs.
   DUM-E keeps watching and reporting.
2. Protected paths: U may never change DUM-E, its own safety and rollback
   logic, key dates, config or the workflows. ``guard_write`` refuses them,
   and ``u/guard_check.py`` fails any U pull request that touches them.

This file is itself protected, so U cannot loosen its own rules.
"""

from collections.abc import Iterable, Mapping
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

import yaml

# Patterns use "/" and match the whole path from the repo root.
PROTECTED_PATHS: tuple[str, ...] = (
    "dume/*",
    "u/safety.py",
    "u/guard_check.py",
    "u/rollback_guard.py",
    "bridge/key_metadata.json",
    "config.yaml",
    ".github/*",
    ".gitleaks.toml",
)

# Branches U opens start with this, so CI knows which PRs are U's.
U_BRANCH_PREFIX = "u/"


class UPaused(RuntimeError):
    """Raised when the kill switch is on."""


class ProtectedPathError(PermissionError):
    """Raised when U tries to change a protected path."""


def _normalise(path: str) -> str:
    clean = path.replace("\\", "/").strip()
    while clean.startswith("./"):
        clean = clean[2:]
    return clean.lstrip("/")


def is_protected(path: str) -> bool:
    """True when ``path`` (relative to the repo root) is off-limits to U."""
    clean = _normalise(path)
    if not clean or ".." in clean.split("/"):
        return True  # unclear or escaping paths are refused, to be safe
    return any(fnmatchcase(clean, pattern) for pattern in PROTECTED_PATHS)


def blocked_paths(paths: Iterable[str]) -> list[str]:
    """The paths from ``paths`` that U is not allowed to touch, sorted."""
    return sorted({_normalise(p) or p for p in paths if is_protected(p)})


def guard_write(path: str) -> None:
    """Call before U writes or deletes a file. Raises if the path is protected."""
    if is_protected(path):
        raise ProtectedPathError(f"U is not allowed to change {_normalise(path) or path!r}.")


def is_paused(config: Mapping[str, Any]) -> bool:
    """Kill switch state. Anything but an explicit ``false`` counts as paused."""
    return config.get("paused", True) is not False


def ensure_not_paused(config_path: str | Path = "config.yaml") -> Mapping[str, Any]:
    """Load config and stop U if paused. A missing or broken config also stops U."""
    try:
        config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise UPaused("U stopped: config.yaml could not be read.") from exc
    if not isinstance(config, Mapping) or is_paused(config):
        raise UPaused("U stopped: kill switch is on (paused: true).")
    return config
