"""Shared leak guard (U-009).

Everything DUM-E or U writes to the public repo (status, logs, reports,
generated tests) must pass through ``sanitize()`` first. It removes API
tokens, emails, phone numbers, raw tracebacks and private names.

Private names are never written in the repo: they are read at runtime from
the ``DUME_PRIVATE_NAMES`` environment variable (comma-separated) and
replaced with "Sir".
"""

from collections.abc import Mapping
import os
import re
from typing import Any

PRIVATE_NAMES_ENV = "DUME_PRIVATE_NAMES"
NAME_PLACEHOLDER = "Sir"

_TRACEBACK_RE = re.compile(
    r"Traceback \(most recent call last\):.*?(?=\n\S|\Z)",
    re.DOTALL,
)
_FILE_LINE_RE = re.compile(r'File "[^"]+", line \d+(?:, in [^\n]+)?')
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\w)"
)
_TOKEN_PREFIX_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|"
    r"github_pat_[A-Za-z0-9_]{8,}|AIza[A-Za-z0-9_-]{8,}|xox[baprs]-[A-Za-z0-9-]{8,})\b"
)
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE)
_KV_SECRET_RE = re.compile(
    r"\b(api[_-]?key|token|secret|password|authorization)\s*([:=])\s*['\"]?([^\s'\";,]+)['\"]?",
    re.IGNORECASE,
)

_SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "authorization",
        "cookie",
        "email",
        "password",
        "phone",
        "secret",
        "token",
    }
)



def _private_names(env: Mapping[str, str] | None = None) -> list[str]:
    """Read private names from the environment, longest first."""
    source = os.environ if env is None else env
    raw = source.get(PRIVATE_NAMES_ENV, "")
    names = [part.strip() for part in raw.split(",") if len(part.strip()) >= 2]
    return sorted(set(names), key=len, reverse=True)


def scrub_names(text: str, env: Mapping[str, str] | None = None) -> str:
    """Replace each private name (whole word, any case) with "Sir"."""
    for name in _private_names(env):
        text = re.sub(rf"\b{re.escape(name)}\b", NAME_PLACEHOLDER, text, flags=re.IGNORECASE)
    return text


def scrub_text(text: str) -> str:
    """Scrub API tokens, PII (emails/phones), and raw tracebacks from text."""
    cleaned = _TRACEBACK_RE.sub("[REDACTED_TRACEBACK]", text)
    cleaned = _FILE_LINE_RE.sub("[REDACTED_TRACEBACK]", cleaned)
    cleaned = _BEARER_RE.sub("Bearer [REDACTED_TOKEN]", cleaned)
    cleaned = _TOKEN_PREFIX_RE.sub("[REDACTED_TOKEN]", cleaned)
    cleaned = _KV_SECRET_RE.sub(r"\1\2[REDACTED_TOKEN]", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    return scrub_names(cleaned)


def scrub_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively scrub sensitive keys and values from a mapping."""
    result: dict[str, Any] = {}
    for raw_key, value in data.items():
        key = str(raw_key)
        if key.lower() in _SENSITIVE_KEYS:
            result[key] = "[REDACTED]"
        elif isinstance(value, Mapping):
            result[key] = scrub_mapping(value)
        elif isinstance(value, list):
            result[key] = [
                scrub_mapping(item)
                if isinstance(item, Mapping)
                else scrub_text(item)
                if isinstance(item, str)
                else item
                for item in value
            ]
        elif isinstance(value, str):
            result[key] = scrub_text(value)
        else:
            result[key] = value
    return result



def sanitize(value: Any) -> Any:
    """Return a safe copy of any str, mapping, list or plain value."""
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, Mapping):
        return scrub_mapping(value)
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    return value
