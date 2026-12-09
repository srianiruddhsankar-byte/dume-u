"""Tests for the fix PR client and pipeline (step 29)."""

import base64
from datetime import datetime, timezone

import pytest

from bridge.jarvis_pr_client import PullRequestError, PullRequestSpec, open_pull_request
from u.action_log import read_log
from u.fix_pipeline import run_fix

NOW = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
ENV = {"JARVIS_PR_TOKEN": "tok-" + "123456"}


class Resp:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


class FakeGitHub:
    def __init__(self, existing_file=False, fail_at=None):
        self.calls, self.existing, self.fail_at = [], existing_file, fail_at

    def __call__(self, method, url, **kw):
        path = url.split("/repos/")[1]
        self.calls.append((method, path, kw))
        if self.fail_at and self.fail_at in path:
            return Resp(500)
        if method == "GET" and "git/ref/heads/" in path:
            return Resp(200, {"object": {"sha": "abc"}})
        if method == "POST" and path.endswith("git/refs"):
            return Resp(201)
        if method == "GET" and "contents/" in path:
            return Resp(200, {"sha": "old"}) if self.existing else Resp(404)
        if method == "PUT":
            return Resp(200)
        if method == "POST" and path.endswith("/pulls"):
            return Resp(201, {"html_url": "https://github.com/o/r/pull/7"})
        return Resp(404)


def _spec(**kw):
    base = dict(repo="o/r", head_branch="u/fix-1", base_branch="main", title="T", body="B", files={"app/x.py": "print(1)\n"})
    base.update(kw)
    return PullRequestSpec(**base)


def test_opens_branch_writes_file_and_opens_pr_without_merging():
    gh = FakeGitHub(existing_file=True)
    url = open_pull_request(_spec(), http_request=gh, environ=ENV)
    assert url.endswith("/pull/7")
    methods = [(m, p.split("?")[0]) for m, p, _ in gh.calls]
    assert ("POST", "o/r/git/refs") in methods and ("POST", "o/r/pulls") in methods
    assert not any("merge" in p for _, p, _ in gh.calls)
    put = next(kw for m, p, kw in gh.calls if m == "PUT")["json"]
    assert put["branch"] == "u/fix-1" and put["sha"] == "old"
    assert base64.b64decode(put["content"]).decode() == "print(1)\n"


def test_token_goes_in_header_only_and_never_in_errors():
    gh = FakeGitHub(fail_at="git/refs")
    with pytest.raises(PullRequestError) as err:
        open_pull_request(_spec(), http_request=gh, environ=ENV)
    assert ENV["JARVIS_PR_TOKEN"] not in str(err.value)
    with pytest.raises(PullRequestError):
        open_pull_request(_spec(), http_request=gh, environ={})


@pytest.mark.parametrize(
    "kw",
    [dict(head_branch="fix-1"), dict(head_branch="main", base_branch="main"), dict(files={}),
     dict(files={".github/workflows/x.yml": "x"}), dict(files={"config.yaml": "x"}), dict(repo="nope")],
)
def test_bad_specs_are_refused_before_any_call(kw):
    gh = FakeGitHub()
    with pytest.raises(PullRequestError):
        open_pull_request(_spec(**kw), http_request=gh, environ=ENV)
    assert gh.calls == []


def _flow(tmp_path, config=None, tests=(True, "ok"), gh=None, issue="P-1", reviewer="APPROVE"):
    gh = gh or FakeGitHub()
    result = run_fix(
        issue, "o/r", "main", "app/x.py", "a = 1\n", "a is wrong", config or {"paused": False},
        coder=lambda p: "a = 2\n", reviewer=lambda p: reviewer, run_tests=lambda p, t: tests,
        base_dir=tmp_path, http_request=gh, environ=ENV, now=NOW,
    )
    return result, gh


def test_good_fix_becomes_pr_report_and_log(tmp_path):
    result, gh = _flow(tmp_path)
    assert result["outcome"] == "done" and result["pr_url"].endswith("/pull/7")
    assert (tmp_path / "reports" / "u").glob("*.md")
    assert [r["outcome"] for r in read_log(tmp_path)][-1] == "done"
    pr_body = next(kw for m, p, kw in gh.calls if m == "POST" and p.endswith("/pulls"))["json"]["body"]
    assert "U never merges" in pr_body


def test_failed_tests_escalate_with_no_pr(tmp_path):
    result, gh = _flow(tmp_path, tests=(False, "1 failed"))
    assert result["outcome"] == "escalated" and result["pr_url"] is None and gh.calls == []
    assert result["report"]


def test_kill_switch_and_cooldown_skip_everything(tmp_path):
    result, gh = _flow(tmp_path, config={"paused": True})
    assert result["outcome"] == "skipped" and gh.calls == []
    first, _ = _flow(tmp_path)
    again, gh2 = _flow(tmp_path)
    assert first["outcome"] == "done" and again["outcome"] == "skipped" and gh2.calls == []


def test_github_failure_is_reported_not_raised(tmp_path):
    result, _ = _flow(tmp_path, gh=FakeGitHub(fail_at="pulls"))
    assert result["outcome"] == "failed" and result["pr_url"] is None
