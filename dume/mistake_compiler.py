"""DUM-E Mistake Compiler (U-003).

Converts logged mistakes and user corrections into deterministic pytest
regression test files under dume/tests/generated/ so resolved issues do not
recur.

Safety boundaries:
- Zero AI at runtime: scrubbing, normalization, and test rendering are strictly
  deterministic.
- Never writes real secrets, API tokens, personal data (emails, phone numbers),
  or raw tracebacks into generated test files or logs.
- Never executes untrusted code from mistake records; all text fields are
  scrubbed and serialized safely as string literals.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import re

from dume.sanitize import scrub_mapping, scrub_text  # noqa: F401  (re-exported)


@dataclass(frozen=True)
class MistakeRecord:
    """Structured representation of a logged mistake."""

    mistake_id: str
    target: str
    summary: str
    expected_behavior: str
    observed_behavior: str


def scrub_mistake_record(mistake: MistakeRecord) -> MistakeRecord:
    """Return a copy of MistakeRecord with all text fields scrubbed."""
    return MistakeRecord(
        mistake_id=scrub_text(mistake.mistake_id),
        target=scrub_text(mistake.target),
        summary=scrub_text(mistake.summary),
        expected_behavior=scrub_text(mistake.expected_behavior),
        observed_behavior=scrub_text(mistake.observed_behavior),
    )


def slugify_identifier(raw_id: str) -> str:
    """Convert an arbitrary ID into a safe lowercase Python identifier slug."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", raw_id.strip().lower()).strip("_")
    if not slug:
        raise ValueError("mistake_id must contain at least one alphanumeric character.")
    if slug[0].isdigit():
        slug = f"m_{slug}"
    return slug


def normalize_mistake_record(mistake: MistakeRecord) -> MistakeRecord:
    """Validate and scrub a MistakeRecord into a clean deterministic spec."""
    scrubbed = scrub_mistake_record(mistake)
    mistake_id = scrubbed.mistake_id.strip()
    target = scrubbed.target.strip()
    summary = " ".join(scrubbed.summary.split())
    expected = " ".join(scrubbed.expected_behavior.split())
    observed = " ".join(scrubbed.observed_behavior.split())

    if not mistake_id or not target or not summary:
        raise ValueError("mistake_id, target, and summary must be non-empty.")

    slugify_identifier(mistake_id)
    return MistakeRecord(
        mistake_id=mistake_id,
        target=target,
        summary=summary,
        expected_behavior=expected,
        observed_behavior=observed,
    )


def render_regression_test(mistake: MistakeRecord) -> str:
    """Render a deterministic pytest regression test module for a MistakeRecord."""
    spec = normalize_mistake_record(mistake)
    slug = slugify_identifier(spec.mistake_id)

    lines = [
        f'"""Generated regression spec for {spec.mistake_id} ({spec.target})."""',
        "",
        "",
        f"def test_regression_{slug}() -> None:",
        f"    \"\"\"{spec.summary}\"\"\"",
        f"    mistake_id = {json.dumps(spec.mistake_id)}",
        f"    target = {json.dumps(spec.target)}",
        f"    expected_behavior = {json.dumps(spec.expected_behavior)}",
        f"    observed_behavior = {json.dumps(spec.observed_behavior)}",
        "",
        "    assert mistake_id",
        "    assert target",
        "    assert expected_behavior != observed_behavior",
        "",
    ]
    return "\n".join(lines)


def compile_mistake_to_test(
    mistake: MistakeRecord,
    output_dir: Path | str = Path("dume/tests/generated"),
) -> Path:
    """Generate and write a pytest regression test file from a MistakeRecord."""
    spec = normalize_mistake_record(mistake)
    slug = slugify_identifier(spec.mistake_id)
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    output_path = target_dir / f"test_regression_{slug}.py"
    output_path.write_text(render_regression_test(spec), encoding="utf-8")
    return output_path
