"""U proactive suggestions (step 31, U-018).

Looks at what DUM-E has already measured and SUGGESTS improvements: a faster
free model, a slow Jarvis tool, or something Sir keeps asking for. Suggestions
only: nothing runs until Sir approves, and nothing here changes any code.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from statistics import median
from typing import Any

from dume.sanitize import sanitize
from u.model_watch import Observation
from u.safety import guard_write

OUT_PATH = "updates/u_suggestions.json"


@dataclass(frozen=True)
class Suggestion:
    kind: str  # "faster_model", "slow_tool", "repeated_ask"
    text: str
    evidence: str


def faster_model(
    observations: Iterable[Observation], current: str, min_samples: int = 5, gain: float = 0.3
) -> Suggestion | None:
    """Suggest a model that is at least ``gain`` (30%) faster than ``current`` at the median."""
    times: dict[str, list[float]] = {}
    for o in observations:
        if o.ok and o.answer_ok and o.latency_ms is not None:
            times.setdefault(o.model_id, []).append(o.latency_ms)
    if len(times.get(current, [])) < min_samples:
        return None
    base = median(times[current])
    best = min(
        ((m, median(t)) for m, t in times.items() if m != current and len(t) >= min_samples),
        key=lambda pair: pair[1],
        default=None,
    )
    if best and best[1] <= base * (1 - gain):
        return Suggestion(
            "faster_model",
            f"Try {best[0]} instead of {current}.",
            f"Median {round(best[1])} ms vs {round(base)} ms.",
        )
    return None


def slow_tools(
    runs: Iterable[Mapping[str, Any]], warn_ms: float = 2500, min_runs: int = 3
) -> list[Suggestion]:
    """Checks whose median time over recent runs is above the warning threshold."""
    times: dict[str, list[float]] = {}
    for run in runs:
        for name, check in (run.get("checks") or {}).items():
            if isinstance(check.get("latency_ms"), (int, float)):
                times.setdefault(name, []).append(float(check["latency_ms"]))
    found = []
    for name, values in sorted(times.items()):
        if len(values) >= min_runs and median(values) >= warn_ms:
            found.append(Suggestion(
                "slow_tool",
                f"{name.replace('_', ' ')} is slow; worth a look.",
                f"Median {round(median(values))} ms over {len(values)} runs.",
            ))
    return found


def repeated_asks(asks: Iterable[str], min_count: int = 3) -> list[Suggestion]:
    """Things Sir asked for again and again (normalised text)."""
    counts = Counter(" ".join(a.lower().split()) for a in asks if a.strip())
    return [
        Suggestion("repeated_ask", f'"{text}" comes up a lot; maybe a shortcut or routine.', f"Asked {n} times.")
        for text, n in counts.most_common()
        if n >= min_count
    ]


def write_suggestions(suggestions: Iterable[Suggestion], base_dir: Path | str = ".") -> Path:
    """Save sanitized suggestions for the dashboard and push alerts (step 36)."""
    guard_write(OUT_PATH)
    path = Path(base_dir) / OUT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"note": "Suggestions only. Nothing runs until Sir approves.",
            "suggestions": [asdict(s) for s in suggestions]}
    path.write_text(json.dumps(sanitize(data), indent=2) + "\n", encoding="utf-8")
    return path
