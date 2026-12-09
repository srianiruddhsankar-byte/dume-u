"""Bridge Jarvis PR Client (step 29, U-008, U-009).

Opens a fix pull request on a target repository (such as Jarvis) through the
GitHub REST API. It only ever:

- creates a new ``u/...`` branch from the base branch,
- writes files on THAT branch,
- opens a PR from it.

There is deliberately no merge call anywhere in this file: only Sir merges.
The token is read from an environment variable, never logged and never put
in an error message. HTTP is passed in as a function so tests use a fake.
"""

import base64
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import os
from typing import Any

from dume.sanitize import sanitize
from u.safety import U_BRANCH_PREFIX, is_protected

API = "https://api.github.com"
Requester = Callable[..., Any]


class PullRequestError(RuntimeError):
    """Plain, token-free reason a PR could not be opened."""


@dataclass
class PullRequestSpec:
    """Metadata required to open a fix pull request."""

    repo: str
    head_branch: str
    base_branch: str
    title: str
    body: str
    files: Mapping[str, str | None] = field(default_factory=dict)  # path -> new full text, None = delete


def _default_requester(method: str, url: str, **kwargs: Any) -> Any:
    import httpx

    return httpx.request(method, url, follow_redirects=False, timeout=20.0, **kwargs)


def validate_spec(spec: PullRequestSpec) -> None:
    if not spec.head_branch.startswith(U_BRANCH_PREFIX):
        raise PullRequestError("U branches must start with u/.")
    if spec.head_branch == spec.base_branch:
        raise PullRequestError("Head and base branch must differ.")
    if not spec.files:
        raise PullRequestError("A fix PR needs at least one file.")
    bad = [p for p in spec.files if is_protected(p)]
    if bad:
        raise PullRequestError("Protected path in fix: " + ", ".join(sorted(bad)))
    if "/" not in spec.repo or spec.repo.count("/") != 1:
        raise PullRequestError("Repo must look like owner/name.")


def github_caller(
    repo: str,
    token_env: str = "JARVIS_PR_TOKEN",
    http_request: Requester | None = None,
    environ: Mapping[str, str] | None = None,
) -> Callable[..., Any]:
    """A small ``call(method, path, ok, **kwargs)`` helper for one repo. Token stays inside."""
    token = (environ if environ is not None else os.environ).get(token_env, "")
    if not token:
        raise PullRequestError(f"Token variable {token_env} is not set.")
    send = http_request or _default_requester
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    def call(method: str, path: str, ok: tuple[int, ...], **kwargs: Any) -> Any:
        if "merge" in path.split("?")[0].split("/"):
            raise PullRequestError("U has no merge access.")
        try:
            response = send(method, f"{API}/repos/{repo}/{path}", headers=headers, **kwargs)
        except Exception as exc:
            raise PullRequestError("GitHub could not be reached.") from exc
        if response.status_code not in ok:
            raise PullRequestError(f"GitHub answered HTTP {response.status_code} for {method} {path.split('?')[0]}.")
        return response

    return call


def open_pull_request(
    spec: PullRequestSpec,
    token_env: str = "JARVIS_PR_TOKEN",
    http_request: Requester | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Create the branch, write the files, open the PR and return its URL."""
    validate_spec(spec)
    call = github_caller(spec.repo, token_env, http_request, environ)

    base = call("GET", f"git/ref/heads/{spec.base_branch}", (200,)).json()
    call("POST", "git/refs", (201,), json={"ref": f"refs/heads/{spec.head_branch}", "sha": base["object"]["sha"]})
    for path, text in spec.files.items():
        existing = call("GET", f"contents/{path}?ref={spec.head_branch}", (200, 404))
        payload: dict[str, Any] = {"message": sanitize(f"U fix: {spec.title}"), "branch": spec.head_branch}
        if existing.status_code == 200:
            payload["sha"] = existing.json()["sha"]
        if text is None:
            if existing.status_code == 200:
                call("DELETE", f"contents/{path}", (200,), json=payload)
            continue
        payload["content"] = base64.b64encode(text.encode("utf-8")).decode("ascii")
        call("PUT", f"contents/{path}", (200, 201), json=payload)
    pr = call(
        "POST",
        "pulls",
        (201,),
        json={
            "title": sanitize(spec.title),
            "body": sanitize(spec.body),
            "head": spec.head_branch,
            "base": spec.base_branch,
            "draft": False,
        },
    ).json()
    return str(pr["html_url"])
