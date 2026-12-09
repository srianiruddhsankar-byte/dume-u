"""U action log and report format (step 21, U-009).

Every U action is one sanitized line in ``logs/u_actions.jsonl``. A finished
fix also gets a plain report in ``reports/u/``: what broke, where, what U
changed, who reviewed it, test results and how many tries.

Logging is allowed even when the kill switch is on, so U can record that it
skipped a job. Writes only ever go to the two U-owned folders above, and every
path is checked with ``u.safety.guard_write`` first.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

from bridge.status_publisher import IST
from dume.sanitize import sanitize
from u.safety import guard_write

LOG_PATH = "logs/u_actions.jsonl"
REPORT_DIR = "reports/u"
OUTCOMES = ("done", "skipped", "failed", "escalated")


@dataclass
class FixReport:
    """Plain facts for the end report of one fix (U-009)."""

    issue_id: str
    what_broke: str
    where: str
    what_changed: str
    reviewer: str
    tests: str
    tries: int
    outcome: str = "done"
    pr_url: str | None = None


def log_action(
    action: str,
    outcome: str,
    detail: str = "",
    base_dir: Path | str = ".",
    now: datetime | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Append one sanitized line to ``logs/u_actions.jsonl`` and return it."""
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {OUTCOMES}")
    moment = (now or datetime.now(timezone.utc)).astimezone(IST)
    line = sanitize(
        {
            "at": moment.isoformat(timespec="seconds"),
            "action": action,
            "outcome": outcome,
            "detail": detail,
            **extra,
        }
    )
    guard_write(LOG_PATH)
    path = Path(base_dir) / LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, sort_keys=True) + "\n")
    return line


def read_log(base_dir: Path | str = ".") -> list[dict[str, Any]]:
    """All logged actions, oldest first. A missing log is empty."""
    path = Path(base_dir) / LOG_PATH
    if not path.is_file():
        return []
    return [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines() if row.strip()]


def render_fix_report(report: FixReport, now: datetime | None = None) -> str:
    """Plain-English markdown end report, sanitized."""
    moment = (now or datetime.now(timezone.utc)).astimezone(IST)
    safe = sanitize(
        {
            "issue": report.issue_id,
            "broke": report.what_broke,
            "where": report.where,
            "changed": report.what_changed,
            "reviewer": report.reviewer,
            "tests": report.tests,
            "pr": report.pr_url or "none yet",
        }
    )
    lines = [
        f"# U fix report {safe['issue']}",
        "",
        f"Written {moment.isoformat(timespec='seconds')} · Outcome: **{report.outcome}** · "
        f"Tries: {report.tries}",
        "",
        f"- **What broke:** {safe['broke']}",
        f"- **Where:** {safe['where']}",
        f"- **What U changed:** {safe['changed']}",
        f"- **Reviewed by:** {safe['reviewer']}",
        f"- **Tests:** {safe['tests']}",
        f"- **Pull request:** {safe['pr']}",
        "",
        "U never merges. Sir decides whether this goes live.",
    ]
    return "\n".join(lines) + "\n"


def write_fix_report(
    report: FixReport,
    base_dir: Path | str = ".",
    now: datetime | None = None,
) -> Path:
    """Save the end report in ``reports/u/`` and log that it was written."""
    moment = (now or datetime.now(timezone.utc)).astimezone(IST)
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", report.issue_id).strip("-") or "issue"
    rel = f"{REPORT_DIR}/{moment.strftime('%Y-%m-%d_%H%M')}_{slug}.md"
    guard_write(rel)
    path = Path(base_dir) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_fix_report(report, moment), encoding="utf-8")
    log_action("fix_report", report.outcome, f"Report {rel}", base_dir, moment, issue=report.issue_id)
    return path
