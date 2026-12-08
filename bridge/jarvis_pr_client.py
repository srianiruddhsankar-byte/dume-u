"""Bridge Jarvis PR Client (U-008, U-009).

Creates and inspects pull requests on target repositories (such as Jarvis)
using a token read from the environment. Never mutates the default branch directly.
"""

from dataclasses import dataclass


@dataclass
class PullRequestSpec:
    """Metadata required to open a fix pull request."""

    repo: str
    head_branch: str
    base_branch: str
    title: str
    body: str


def open_pull_request(spec: PullRequestSpec, token_env: str = "GITHUB_TOKEN") -> str:
    """Open a pull request on the target repository and return its URL."""
    raise NotImplementedError("Pull request creation not implemented yet.")
