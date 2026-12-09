"""Tests for auto undo (step 30)."""

import base64
from datetime import datetime, timedelta, timezone

import pytest

from bridge.jarvis_pr_client import PullRequestError
from u.rollback_guard import assess_post_merge_health, execute_rollback

MERGE = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
ENV = {"JARVIS_PR_TOKEN": "tok-" + "123456"}


def _run(minutes, status):
    return {"run_at": (MERGE + timedelta(minutes=minutes)).isoformat(), "overall_status": status}


def test_red_after_green_means_rollback():
    a = assess_post_merge_health("abc", MERGE, [_run(-30, "GREEN"), _run(5, "RED")])
    assert a.should_rollback


def test_two_ambers_mean_rollback_one_does_not():
    assert assess_post_merge_health("a", MERGE, [_run(-5, "GREEN"), _run(3, "AMBER"), _run(9, "AMBER")]).should_rollback
    assert not assess_post_merge_health("a", MERGE, [_run(-5, "GREEN"), _run(3, "AMBER")]).should_rollback


def test_no_rollback_when_already_bad_no_data_or_outside_window():
    assert not assess_post_merge_health("a", MERGE, [_run(-5, "RED"), _run(5, "RED")]).should_rollback
    assert not assess_post_merge_health("a", MERGE, [_run(-5, "GREEN")]).should_rollback
    assert not assess_post_merge_health("a", MERGE, [_run(-5, "GREEN"), _run(60, "RED")], 900).should_rollback


class Resp:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


def _b64(t):
    return base64.b64encode(t.encode()).decode()


class FakeGitHub:
    def __init__(self, parents=1, files=None):
        self.calls = []
        self.parents = [{"sha": f"p{i}"} for i in range(parents)]
        self.files = files or [
            {"filename": "app/x.py", "status": "modified"},
            {"filename": "app/new.py", "status": "added"},
        ]

    def __call__(self, method, url, **kw):
        path = url.split("/repos/o/r/")[1]
        self.calls.append((method, path, kw))
        if method == "GET" and path.startswith("commits/"):
            return Resp(200, {"parents": self.parents, "files": self.files})
        if method == "GET" and path.startswith("contents/") and "ref=p0" in path:
            return Resp(200, {"content": _b64("old\n")})
        if method == "GET" and path.startswith("contents/"):
            return Resp(200, {"sha": "cur"})
        if method == "GET" and path.startswith("git/ref/heads/"):
            return Resp(200, {"object": {"sha": "base"}})
        if method == "POST" and path == "git/refs":
            return Resp(201)
        if method in ("PUT", "DELETE"):
            return Resp(200)
        if method == "POST" and path == "pulls":
            return Resp(201, {"html_url": "https://github.com/o/r/pull/9"})
        return Resp(404)


def test_revert_pr_restores_old_files_and_deletes_added_ones():
    gh = FakeGitHub()
    url = execute_rollback("o/r", "abcdef1234", "main", "RED", gh, ENV)
    assert url.endswith("/pull/9")
    put = next(kw["json"] for m, p, kw in gh.calls if m == "PUT")
    assert base64.b64decode(put["content"]).decode() == "old\n" and put["branch"] == "u/revert-abcdef1"
    assert any(m == "DELETE" and "app/new.py" in p for m, p, _ in gh.calls)
    assert not any("merge" in p for _, p, _ in gh.calls)


def test_merge_commits_and_protected_files_are_refused():
    with pytest.raises(PullRequestError):
        execute_rollback("o/r", "abc", http_request=FakeGitHub(parents=2), environ=ENV)
    gh = FakeGitHub(files=[{"filename": ".github/workflows/ci.yml", "status": "modified"}])
    with pytest.raises(PullRequestError):
        execute_rollback("o/r", "abc", http_request=gh, environ=ENV)
    assert not any(m in ("POST", "PUT") for m, _, _ in gh.calls)


def test_caller_refuses_any_merge_route():
    from bridge.jarvis_pr_client import github_caller
    gh = FakeGitHub()
    call = github_caller("o/r", http_request=gh, environ=ENV)
    with pytest.raises(PullRequestError):
        call("PUT", "pulls/9/merge", (200,))
    assert gh.calls == []
