"""U Rollback Guard (step 30, U-012).

After Sir merges a U fix, DUM-E keeps patrolling. If health DROPS inside the
rollback window (it was GREEN before the merge, then a RED run or two non-GREEN
runs after it), U opens a revert pull request. The revert still needs Sir's
merge: nothing reaches main without approval. This file is protected, so U
can never change it.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
import base64
from typing import Any

from bridge.jarvis_pr_client import (
    PullRequestError,
    PullRequestSpec,
    Requester,
    github_caller,
    open_pull_request,
)


@dataclass
class RollbackAssessment:
    """Assessment of whether a recently merged fix caused a regression."""

    commit_sha: str
    should_rollback: bool
    reason: str


def _when(row: Mapping[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(row["run_at"]))
    except (KeyError, ValueError):
        return None


def assess_post_merge_health(
    commit_sha: str,
    merged_at: datetime,
    runs: Iterable[Mapping[str, Any]],
    window_seconds: int = 900,
) -> RollbackAssessment:
    """Judge DUM-E runs (``logs/dume_runs.jsonl`` rows) around a merge."""
    rows = sorted((r for r in runs if _when(r)), key=_when)
    before = [r for r in rows if _when(r) < merged_at]
    end = merged_at + timedelta(seconds=window_seconds)
    after = [r for r in rows if merged_at <= _when(r) <= end]
    if not after:
        return RollbackAssessment(commit_sha, False, "No DUM-E run since the merge yet.")
    if not before or before[-1].get("overall_status") != "GREEN":
        return RollbackAssessment(commit_sha, False, "Health was not green before the merge; Claude should look.")
    statuses = [r.get("overall_status") for r in after]
    if "RED" in statuses:
        return RollbackAssessment(commit_sha, True, "Health went RED after the merge.")
    if sum(s != "GREEN" for s in statuses) >= 2:
        return RollbackAssessment(commit_sha, True, "Health dropped in two runs after the merge.")
    return RollbackAssessment(commit_sha, False, "Health held after the merge.")


def build_revert_files(call: Any, commit_sha: str) -> dict[str, str | None]:
    """Files as they were before ``commit_sha`` (None = file was added, so delete it)."""
    commit = call("GET", f"commits/{commit_sha}", (200,)).json()
    parents = commit.get("parents") or []
    if len(parents) != 1:
        raise PullRequestError("Only single-parent (squash) merges can be undone automatically.")
    parent = parents[0]["sha"]
    files: dict[str, str | None] = {}

    def old_text(path: str) -> str:
        body = call("GET", f"contents/{path}?ref={parent}", (200,)).json()
        return base64.b64decode(body["content"]).decode("utf-8")

    for entry in commit.get("files") or []:
        name, status = entry["filename"], entry.get("status")
        if status == "added":
            files[name] = None
        elif status == "renamed":
            files[name] = None
            files[entry["previous_filename"]] = old_text(entry["previous_filename"])
        else:  # modified, removed, changed
            files[name] = old_text(name)
    if not files:
        raise PullRequestError("The merge changed no files.")
    return files


def execute_rollback(
    repo: str,
    commit_sha: str,
    base_branch: str = "main",
    reason: str = "",
    http_request: Requester | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Open a revert PR for a regressing merge and return its URL. Never merges."""
    call = github_caller(repo, http_request=http_request, environ=environ)
    short = commit_sha[:7]
    spec = PullRequestSpec(
        repo=repo,
        head_branch=f"u/revert-{short}",
        base_branch=base_branch,
        title=f"U auto undo: revert {short}",
        body=(
            f"Health dropped after merge {short}. {reason}\n\n"
            "This puts the changed files back as they were. U never merges. "
            "Sir decides whether this goes live."
        ),
        files=build_revert_files(call, commit_sha),
    )
    return open_pull_request(spec, http_request=http_request, environ=environ)
