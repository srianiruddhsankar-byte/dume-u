"""U fix pipeline (step 29, U-008, U-009): one issue from start to a PR for Sir.

Order of checks: kill switch, per-issue cooldown, then the code surgeon loop
(steps 27 and 28). Whatever happens, an end report is written and logged.
Only a fix that is approved AND passes tests becomes a pull request, and the
PR still needs Sir's merge. U has no merge access.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from bridge.jarvis_pr_client import PullRequestError, PullRequestSpec, Requester, open_pull_request
from u.action_log import FixReport, log_action, read_log, render_fix_report, write_fix_report
from u.code_surgeon import Coder, Reviewer, TestRunner, propose_branch_fix
from u.safe_rules import cooldown_active
from u.safety import is_paused


def run_fix(
    issue_id: str,
    repo: str,
    base_branch: str,
    path: str,
    source: str,
    failure_summary: str,
    config: Mapping[str, Any],
    coder: Coder,
    reviewer: Reviewer,
    run_tests: TestRunner,
    base_dir: Path | str = ".",
    http_request: Requester | None = None,
    environ: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run the whole fix flow. Returns ``{"outcome", "pr_url", "report"}``."""
    if is_paused(config):
        log_action("fix", "skipped", "Kill switch is on.", base_dir, now, issue=issue_id)
        return {"outcome": "skipped", "pr_url": None, "report": None}
    cooldown = int((config.get("retry_and_cooldown") or {}).get("auto_fix_cooldown_seconds", 300))
    if cooldown_active(issue_id, read_log(base_dir), cooldown, now):
        log_action("fix", "skipped", "Cooldown is active.", base_dir, now, issue=issue_id)
        return {"outcome": "skipped", "pr_url": None, "report": None}

    attempt = propose_branch_fix(issue_id, path, source, failure_summary, coder, reviewer, run_tests)
    outcome = "done" if attempt.outcome == "ready" else "escalated"
    if attempt.outcome == "ready":
        title = f"U fix for {issue_id}"
        report = FixReport(
            issue_id, failure_summary, path, "Small fix to this one file (see the diff).",
            attempt.reviewer_model, "All tests passed" if attempt.tests_passed else "Not run",
            attempt.attempt_number, outcome,
        )
        spec = PullRequestSpec(repo, attempt.branch_name, base_branch, title,
                               render_fix_report(report, now), {path: attempt.fixed_text})
        try:
            attempt.pr_url = open_pull_request(spec, http_request=http_request, environ=environ)
        except PullRequestError as exc:
            outcome = "failed"
            attempt.notes.append(str(exc))
    final = FixReport(
        issue_id, failure_summary, path,
        "Nothing merged; " + (" ".join(attempt.notes[-2:]) if outcome != "done" else "fix opened as a PR."),
        attempt.reviewer_model, "All tests passed" if attempt.tests_passed else "Did not pass",
        attempt.attempt_number, outcome, attempt.pr_url,
    )
    report_path = write_fix_report(final, base_dir, now)
    log_action("fix", outcome, "; ".join(attempt.notes[-1:]), base_dir, now, issue=issue_id)
    return {"outcome": outcome, "pr_url": attempt.pr_url, "report": str(report_path)}
