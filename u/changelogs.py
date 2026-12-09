"""Four weekly changelogs (step 32, U-015).

Every week, one short plain file each in ``updates/``:
- ``changelog_jarvis.md``: what changed in Jarvis (merged PRs, given by the caller);
- ``changelog_dume.md``: DUM-E's week (runs, GREEN share, red runs);
- ``changelog_u.md``: what U did (actions by outcome);
- ``changelog_fixes.md``: fix reports (issue, outcome).
All sanitized. Inputs are DUM-E's and U's own logs, so no AI and no Jarvis call.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from bridge.status_publisher import IST
from dume.sanitize import sanitize
from u.safety import guard_write

NAMES = ("jarvis", "dume", "u", "fixes")


def _in_week(value: Any, start: datetime, end: datetime) -> bool:
    try:
        return start <= datetime.fromisoformat(str(value)) < end
    except ValueError:
        return False


def build_changelogs(
    now: datetime,
    dume_runs: Iterable[Mapping[str, Any]],
    u_actions: Iterable[Mapping[str, Any]],
    jarvis_changes: Iterable[str] = (),
) -> dict[str, str]:
    """Markdown text for each of the four changelogs for the 7 days before ``now``."""
    end = now.astimezone(IST)
    start = end - timedelta(days=7)
    week = f"{start.date()} to {end.date()}"
    runs = [r for r in dume_runs if _in_week(r.get("run_at"), start, end)]
    acts = [a for a in u_actions if _in_week(a.get("at"), start, end)]
    fixes = [a for a in acts if a.get("action") == "fix"]

    jarvis = [f"- {sanitize(c)}" for c in jarvis_changes] or ["- No changes recorded."]
    statuses = Counter(r.get("overall_status") for r in runs)
    green = round(100 * statuses["GREEN"] / len(runs)) if runs else None
    dume = [
        f"- Patrol runs: {len(runs)}",
        f"- Green: {green}%" if green is not None else "- Green: no runs",
        f"- Red runs: {statuses['RED']}",
    ]
    outcome = Counter(a.get("outcome") for a in acts)
    u = [f"- Actions: {len(acts)}"] + [f"- {k}: {v}" for k, v in sorted(outcome.items())]
    fix_lines = [f"- {sanitize(str(a.get('issue', '?')))}: {a.get('outcome')}" for a in fixes] or ["- No fixes this week."]

    def page(title: str, lines: list[str]) -> str:
        return f"# {title} changelog, {week}\n\n" + "\n".join(lines) + "\n"

    return {
        "jarvis": page("Jarvis", jarvis),
        "dume": page("DUM-E", dume),
        "u": page("U", u),
        "fixes": page("Fixes", fix_lines),
    }


def write_changelogs(pages: Mapping[str, str], base_dir: Path | str = ".") -> list[Path]:
    """Write the four files in ``updates/`` (replaced each week)."""
    written = []
    for name in NAMES:
        rel = f"updates/changelog_{name}.md"
        guard_write(rel)
        path = Path(base_dir) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pages[name], encoding="utf-8")
        written.append(path)
    return written
