"""Fake Jarvis for tests (step 5).

A tiny in-memory stand-in for the Stage 0 test routes, so DUM-E is fully
tested without touching the real Jarvis. Pass an instance as ``http_request``.
It refuses any request without ``X-Dume-Test-Run: true``, like Stage 0 will.
"""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

TEST_TAG = "[DUME-TEST]"
RESOURCES = ("reminders", "calendar", "notes")


@dataclass
class FakeResponse:
    status_code: int
    body: Any = None

    def json(self) -> Any:
        if self.body is None:
            raise ValueError("No JSON body")
        return self.body


@dataclass
class FakeJarvis:
    """Callable fake: ``fake(method, url, headers=..., json=..., timeout=...)``."""

    down: bool = False
    broken_paths: set[str] = field(default_factory=set)
    qa_answer: str = "OK"
    items: dict[str, dict[str, str]] = field(default_factory=dict)
    calls: list[tuple[str, str]] = field(default_factory=list)
    mistakes: list[dict[str, str]] = field(default_factory=list)  # the mistake inbox
    done_mistakes: list[str] = field(default_factory=list)
    _next_id: int = 1

    def __call__(self, method: str, url: str, **kwargs: Any) -> FakeResponse:
        path = urlparse(url).path.rstrip("/") or "/"
        self.calls.append((method, path))
        headers = kwargs.get("headers") or {}
        if self.down:
            return FakeResponse(503)
        if headers.get("X-Dume-Test-Run") != "true":
            return FakeResponse(403, {"error": "missing test header"})
        if path in self.broken_paths:
            return FakeResponse(500)
        return self._route(method, path, kwargs.get("json"))

    def _route(self, method: str, path: str, payload: Any) -> FakeResponse:
        parts = path.strip("/").split("/")
        if method == "GET" and path == "/health":
            return FakeResponse(200, {"status": "ok"})
        if method == "DELETE" and path == "/test-cleanup":
            stale = [key for key, item in self.items.items() if TEST_TAG in str(item)]
            for key in stale:
                del self.items[key]
            return FakeResponse(200, {"deleted": len(stale)})
        if method == "GET" and path == "/mistakes/inbox":
            return FakeResponse(200, {"mistakes": list(self.mistakes)})
        if method == "POST" and len(parts) == 3 and parts[0] == "mistakes" and parts[2] == "done":
            self.done_mistakes.append(parts[1])
            self.mistakes = [m for m in self.mistakes if m.get("id") != parts[1]]
            return FakeResponse(200)
        if method == "POST" and path == "/qa":
            return FakeResponse(200, {"answer": self.qa_answer})
        if parts[0] in RESOURCES and len(parts) == 1 and method == "POST":
            if TEST_TAG not in str(payload):
                return FakeResponse(400, {"error": "test items must be tagged"})
            item_id = f"{parts[0]}-{self._next_id}"
            self._next_id += 1
            self.items[item_id] = {"resource": parts[0], "data": str(payload)}
            return FakeResponse(201, {"id": item_id})
        if parts[0] in RESOURCES and len(parts) == 2:
            item = self.items.get(parts[1])
            if item is None or item["resource"] != parts[0]:
                return FakeResponse(404)
            if method == "GET":
                return FakeResponse(200, {"id": parts[1], **item})
            if method == "DELETE":
                del self.items[parts[1]]
                return FakeResponse(204)
        return FakeResponse(404)
