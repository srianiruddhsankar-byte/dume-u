"""U Code Surgeon (steps 27 and 28, U-008, U-009).

Branch-based fix loop for ONE failing file:

1. A free coding model gets only the failing file plus DUM-E's short failure
   summary (never the whole repo) and returns the fixed file.
2. The change must be small (minimal diff) and must not touch a protected path.
3. A second free model reviews the diff.
4. DUM-E's tests run on the fixed file.
5. Rejected or failing? Try again with the reason, at most 3 tries, then hand
   the issue to Claude (``outcome == "escalated"``).

The AI calls and the test run are passed in as plain functions, so this module
is tested with fakes and never calls a real AI or Jarvis by itself. It never
writes to disk or opens a PR (that is step 29); it returns the proposed file.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
import difflib

from dume.sanitize import sanitize
from u.safety import is_protected

MAX_ATTEMPTS = 3
MAX_CHANGED_LINES = 40

# coder(prompt) -> full fixed file text
Coder = Callable[[str], str]
# reviewer(prompt) -> reply starting with APPROVE or REJECT
Reviewer = Callable[[str], str]
# run_tests(path, new_text) -> (passed, short summary)
TestRunner = Callable[[str, str], tuple[bool, str]]


@dataclass
class FixAttempt:
    """Result of the fix loop for one issue (U-008)."""

    issue_id: str
    branch_name: str
    attempt_number: int = 0
    reviewer_model: str = ""
    tests_passed: bool = False
    pr_url: str | None = None
    outcome: str = "escalated"  # "ready" (needs Sir's review) or "escalated"
    path: str = ""
    fixed_text: str = ""
    diff: str = ""
    notes: list[str] = field(default_factory=list)


def branch_for(issue_id: str) -> str:
    """U's branch name for an issue. Always starts with ``u/``."""
    safe = "".join(c if c.isalnum() else "-" for c in issue_id.lower()).strip("-") or "issue"
    return f"u/fix-{safe}"


def make_diff(path: str, old: str, new: str) -> str:
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{path}", f"b/{path}"
        )
    )


def changed_lines(old: str, new: str) -> int:
    """Number of added plus removed lines."""
    count = 0
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith(("+ ", "- ")):
            count += 1
    return count


def coder_prompt(path: str, source: str, failure: str, feedback: str) -> str:
    text = (
        "Fix the failure below with the smallest possible change. "
        "Return the complete fixed file only.\n"
        f"File: {path}\nFailure: {sanitize(failure)}\n"
    )
    if feedback:
        text += f"Last try was not accepted: {sanitize(feedback)}\n"
    return text + f"--- file ---\n{source}"


def reviewer_prompt(path: str, failure: str, diff: str) -> str:
    return (
        "Review this fix. Reply APPROVE or REJECT: <short reason>. Reject if it is large, "
        "unrelated, weakens a check or touches secrets.\n"
        f"File: {path}\nFailure: {sanitize(failure)}\n--- diff ---\n{diff}"
    )


def propose_branch_fix(
    issue_id: str,
    path: str,
    source: str,
    failure_summary: str,
    coder: Coder,
    reviewer: Reviewer,
    run_tests: TestRunner,
    reviewer_model: str = "reviewer",
    max_attempts: int = MAX_ATTEMPTS,
) -> FixAttempt:
    """Run the fix-review-test loop. Never touches main, disk or GitHub."""
    attempt = FixAttempt(issue_id, branch_for(issue_id), reviewer_model=reviewer_model, path=path)
    if is_protected(path):
        attempt.notes.append("File is protected; U may not change it.")
        return attempt

    feedback = ""
    for number in range(1, min(max_attempts, MAX_ATTEMPTS) + 1):
        attempt.attempt_number = number
        try:
            fixed = coder(coder_prompt(path, source, failure_summary, feedback))
        except Exception:  # AI down or limit hit: plain note, try again
            feedback = "The coding model did not answer."
            attempt.notes.append(f"Try {number}: {feedback}")
            continue
        if not fixed.strip() or fixed == source:
            feedback = "No change was returned."
        elif changed_lines(source, fixed) > MAX_CHANGED_LINES:
            feedback = f"Change too large (over {MAX_CHANGED_LINES} lines); make it smaller."
        else:
            diff = make_diff(path, source, fixed)
            try:
                verdict = reviewer(reviewer_prompt(path, failure_summary, diff)).strip()
            except Exception:
                verdict = "REJECT: the reviewer did not answer."
            if not verdict.upper().startswith("APPROVE"):
                feedback = verdict.removeprefix("REJECT:").strip() or "Reviewer rejected it."
            else:
                passed, summary = run_tests(path, fixed)
                if passed:
                    attempt.tests_passed = True
                    attempt.fixed_text, attempt.diff, attempt.outcome = fixed, diff, "ready"
                    attempt.notes.append(f"Try {number}: approved and tests passed.")
                    return attempt
                feedback = f"Tests failed: {summary}"
        attempt.notes.append(f"Try {number}: {feedback}")
    attempt.notes.append("Out of tries; handing to Claude.")
    return attempt
