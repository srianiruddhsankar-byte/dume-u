"""Mistake inbox (step 22, U-003).

Pulls "that's wrong, Jarvis" cases from Jarvis's mistake inbox (a Stage 0
route, built later), scrubs each one and turns it into a regression test with
``dume.mistake_compiler``. No AI. Works against the fake Jarvis until Gate A.

The route names are guesses until Stage 0 exists (P-010), so they are read
from ``config.yaml`` under ``routes`` and can be changed there.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dume.inspector import HttpRequester, _with_test_header
from dume.mistake_compiler import MistakeRecord, compile_mistake_to_test

DEFAULT_ROUTES = {"mistake_inbox": "/mistakes/inbox", "mistake_done": "/mistakes/{id}/done"}
REQUIRED_FIELDS = ("id", "target", "summary")


def _route(config: Mapping[str, Any], name: str) -> str:
    return str((config.get("routes") or {}).get(name) or DEFAULT_ROUTES[name])


def parse_mistake(raw: Mapping[str, Any]) -> MistakeRecord:
    """Turn one raw inbox item into a MistakeRecord. Raises ValueError if unusable."""
    if not all(str(raw.get(key) or "").strip() for key in REQUIRED_FIELDS):
        raise ValueError("Inbox item needs id, target and summary.")
    return MistakeRecord(
        mistake_id=str(raw["id"]),
        target=str(raw["target"]),
        summary=str(raw["summary"]),
        expected_behavior=str(raw.get("expected") or ""),
        observed_behavior=str(raw.get("observed") or "(not recorded)"),
    )


def process_inbox(
    base_url: str,
    config: Mapping[str, Any],
    output_dir: Path | str = Path("dume/tests/generated"),
    http_request: HttpRequester | None = None,
) -> dict[str, Any]:
    """Fetch the inbox, write one test per item, mark each item done.

    A bad item is skipped and counted, never fatal. If the inbox cannot be
    read at all, nothing is written and ``error`` says why (no raw details).
    """
    requester = _with_test_header(http_request)
    base = base_url.rstrip("/")
    result: dict[str, Any] = {"written": [], "skipped": 0, "error": ""}
    try:
        response = requester("GET", base + _route(config, "mistake_inbox"), timeout=10.0)
        if response.status_code != 200:
            result["error"] = f"Inbox answered HTTP {response.status_code}."
            return result
        items = response.json().get("mistakes", [])
    except Exception:  # network or bad JSON; keep the message plain
        result["error"] = "Inbox could not be read."
        return result

    for raw in items:
        try:
            record = parse_mistake(raw)
            path = compile_mistake_to_test(record, output_dir)
        except (ValueError, AttributeError, TypeError):
            result["skipped"] += 1
            continue
        result["written"].append(str(path))
        done = _route(config, "mistake_done").replace("{id}", str(record.mistake_id))
        try:
            requester("POST", base + done, timeout=10.0)
        except Exception:
            pass  # test already written; item stays in the inbox and is rewritten identically
    return result
