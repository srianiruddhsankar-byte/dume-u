"""Free AI clients for U (U-020).

One plain caller for the three free providers in ``bridge/models.json``.
All three speak the same OpenAI-style chat API, so one small function covers
them. Keys come only from environment variables (GitHub Secrets), by name:

- google     -> ``GEMINI_API_KEY``
- groq       -> ``GROQ_API_KEY``
- openrouter -> ``OPENROUTER_API_KEY``

A key is never logged, returned or put in an error. Errors carry the provider
and HTTP status only, never the reply body.

``ModelCaller`` plugs straight into the code surgeon as the coder or reviewer:
it picks the best model for its role (step 23), and if that model fails it
moves to the next one (the step 24 "switch to a backup model" rule).
Tested with a fake HTTP function only; real use needs the keys and Gate A.
"""

from collections.abc import Callable, Iterable, Mapping
import os
from typing import Any

from u.models import pick_model

PROVIDERS: dict[str, tuple[str, str]] = {
    "google": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}

# http_request(method, url, headers=..., json=..., timeout=...) -> response
Requester = Callable[..., Any]


class AIError(RuntimeError):
    """Plain, key-free reason an AI call failed."""


def _default_requester(method: str, url: str, **kwargs: Any) -> Any:
    import httpx

    return httpx.request(method, url, follow_redirects=False, **kwargs)


def ask(
    model: Mapping[str, Any],
    prompt: str,
    http_request: Requester | None = None,
    environ: Mapping[str, str] | None = None,
    timeout: float = 60.0,
) -> str:
    """Send one prompt to one model and return its text answer."""
    provider = str(model.get("provider", ""))
    if provider not in PROVIDERS:
        raise AIError(f"Unknown provider {provider!r}.")
    url, key_env = PROVIDERS[provider]
    key = (environ if environ is not None else os.environ).get(key_env, "")
    if not key:
        raise AIError(f"Key variable {key_env} is not set.")
    request = http_request or _default_requester
    try:
        response = request(
            "POST",
            url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": model["id"],
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            },
            timeout=timeout,
        )
    except Exception as exc:  # network down, timeout
        raise AIError(f"{provider} could not be reached ({type(exc).__name__}).") from None
    status = getattr(response, "status_code", 0)
    if status != 200:
        raise AIError(f"{provider} answered HTTP {status}.")
    try:
        text = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise AIError(f"{provider} sent a reply U could not read.") from None
    if not isinstance(text, str) or not text.strip():
        raise AIError(f"{provider} sent an empty answer.")
    return text


class ModelCaller:
    """A coder or reviewer function backed by the free models.

    Call it with a prompt to get text back. Tries models for ``role`` in
    priority order and moves to the next one if a model fails. ``last_model``
    says which model answered; ``failures`` lists key-free reasons.
    """

    def __init__(
        self,
        role: str,
        models: Iterable[Mapping[str, Any]],
        allowlist: Iterable[str] | None = None,
        used_today: Mapping[str, int] | None = None,
        http_request: Requester | None = None,
        environ: Mapping[str, str] | None = None,
        max_models: int = 3,
    ) -> None:
        self.role = role
        self.models = [dict(m) for m in models]
        self.allowlist = None if allowlist is None else list(allowlist)
        self.used_today = dict(used_today or {})
        self.http_request = http_request
        self.environ = environ
        self.max_models = max_models
        self.last_model = ""
        self.failures: list[str] = []

    def __call__(self, prompt: str) -> str:
        tried: list[str] = []
        while len(tried) < self.max_models:
            model = pick_model(self.models, self.role, self.allowlist, tried, self.used_today)
            if model is None:
                break
            tried.append(model["id"])
            try:
                answer = ask(model, prompt, self.http_request, self.environ)
            except AIError as exc:
                self.failures.append(f"{model['id']}: {exc}")
                continue
            self.used_today[model["id"]] = self.used_today.get(model["id"], 0) + 1
            self.last_model = model["id"]
            return answer
        raise AIError(f"No free {self.role} model answered.")
