"""Tests for the free AI clients (U-020). Fake HTTP only, no real AI."""

import pytest

from bridge.ai_clients import AIError, ModelCaller, ask
from u.code_surgeon import propose_branch_fix

FAKE_KEY = "fake" + "-" + "k" * 12
ENV = {"GEMINI_API_KEY": FAKE_KEY, "GROQ_API_KEY": FAKE_KEY, "OPENROUTER_API_KEY": FAKE_KEY}

MODELS = [
    {"id": "coder-a", "provider": "google", "role": "coder", "priority": 1, "enabled": True, "daily_limit": 5},
    {"id": "review-a", "provider": "openrouter", "role": "reviewer", "priority": 2, "enabled": True, "daily_limit": 5},
    {"id": "backup-a", "provider": "groq", "role": "fallback", "priority": 3, "enabled": True, "daily_limit": 5},
]


class FakeResponse:
    def __init__(self, status, data):
        self.status_code = status
        self._data = data

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


def reply(text):
    return {"choices": [{"message": {"content": text}}]}


class FakeHTTP:
    """Answers per provider host; records calls."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        for host, answer in self.answers.items():
            if host in url:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return FakeResponse(404, {})


def test_ask_sends_openai_style_request_with_key_in_header_only():
    http = FakeHTTP({"googleapis": FakeResponse(200, reply("fixed"))})
    assert ask(MODELS[0], "hello", http, ENV) == "fixed"
    method, url, kwargs = http.calls[0]
    assert method == "POST" and url.endswith("/chat/completions")
    assert kwargs["headers"]["Authorization"] == f"Bearer {FAKE_KEY}"
    assert kwargs["json"]["model"] == "coder-a"
    assert FAKE_KEY not in str(kwargs["json"])


def test_missing_key_names_the_variable_not_a_value():
    with pytest.raises(AIError, match="GROQ_API_KEY"):
        ask(MODELS[2], "hi", FakeHTTP({}), {})


@pytest.mark.parametrize(
    "answer, words",
    [
        (FakeResponse(429, {"error": "secret body"}), "HTTP 429"),
        (FakeResponse(200, ValueError("bad json")), "could not read"),
        (FakeResponse(200, reply("   ")), "empty"),
        (TimeoutError("slow"), "could not be reached"),
    ],
)
def test_errors_are_plain_and_key_free(answer, words):
    with pytest.raises(AIError) as exc:
        ask(MODELS[0], "hi", FakeHTTP({"googleapis": answer}), ENV)
    assert words in str(exc.value)
    assert FAKE_KEY not in str(exc.value) and "secret body" not in str(exc.value)


def test_unknown_provider_is_refused():
    with pytest.raises(AIError, match="Unknown provider"):
        ask({"id": "x", "provider": "other"}, "hi", FakeHTTP({}), ENV)


def test_caller_moves_to_backup_model_when_first_fails():
    http = FakeHTTP({"googleapis": FakeResponse(503, {}), "groq": FakeResponse(200, reply("from backup"))})
    coder = ModelCaller("coder", MODELS, http_request=http, environ=ENV)
    assert coder("fix it") == "from backup"
    assert coder.last_model == "backup-a"
    assert coder.failures == ["coder-a: google answered HTTP 503."]


def test_caller_respects_allowlist_and_daily_limit():
    http = FakeHTTP({"googleapis": FakeResponse(200, reply("a")), "groq": FakeResponse(200, reply("b"))})
    off_list = ModelCaller("coder", MODELS, allowlist=["backup-a"], http_request=http, environ=ENV)
    assert off_list("x") == "b"
    used_up = ModelCaller("coder", MODELS, used_today={"coder-a": 5}, http_request=http, environ=ENV)
    assert used_up("x") == "b"


def test_caller_raises_when_no_model_answers():
    caller = ModelCaller("coder", MODELS, http_request=FakeHTTP({}), environ=ENV)
    with pytest.raises(AIError, match="No free coder model"):
        caller("x")
    assert len(caller.failures) == 2  # coder + fallback, each tried once


def test_callers_plug_into_code_surgeon():
    source = "def add(a, b):\n    return a - b\n"
    fixed = "def add(a, b):\n    return a + b\n"
    http = FakeHTTP({"googleapis": FakeResponse(200, reply(fixed)),
                     "openrouter": FakeResponse(200, reply("APPROVE: small and correct"))})
    coder = ModelCaller("coder", MODELS, http_request=http, environ=ENV)
    reviewer = ModelCaller("reviewer", MODELS, http_request=http, environ=ENV)
    attempt = propose_branch_fix("I-1", "app/math.py", source, "add is wrong", coder, reviewer,
                                 lambda path, text: (True, "ok"))
    assert attempt.outcome == "ready" and attempt.fixed_text == fixed
    assert coder.last_model == "coder-a" and reviewer.last_model == "review-a"
