"""U Code Surgeon (U-008, U-009).

Handles the branch-based fix pipeline: drafts a patch using a free coding
model, submits it for secondary free-AI review, reruns tests up to 3 attempts,
and opens a PR for human review or escalates on repeated failure.
"""

from dataclasses import dataclass


@dataclass
class FixAttempt:
    """Tracks a single automated fix attempt on an isolated branch."""

    issue_id: str
    branch_name: str
    attempt_number: int
    reviewer_model: str
    tests_passed: bool
    pr_url: str | None = None


def propose_branch_fix(issue_id: str, max_attempts: int = 3) -> FixAttempt:
    """Run the fix-review-test loop on a separate branch without touching main."""
    raise NotImplementedError("Code surgeon fix pipeline not implemented yet.")
