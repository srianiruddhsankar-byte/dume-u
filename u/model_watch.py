"""U model watch (step 26, U-013).

Watches the free AIs for trouble and advises moving off a model that gets
slow, keeps failing or is shut down. Inputs are plain observations (DUM-E's
own timings and answers); decisions only, nothing is changed here.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import median
from typing import Any

GONE_STATUS = (404, 410)  # model not found / retired


@dataclass(frozen=True)
class Observation:
    """One call to a model as seen by DUM-E."""

    model_id: str
    ok: bool
    latency_ms: float | None = None
    status_code: int | None = None
    answer_ok: bool = True  # DUM-E's quick answer check (bad = nonsense or empty)


@dataclass(frozen=True)
class ModelVerdict:
    model_id: str
    healthy: bool
    problem: str  # "", "gone", "failing", "slow", "bad_answers"
    detail: str


def judge_model(
    observations: Iterable[Observation],
    slow_ms: float = 8000,
    max_error_rate: float = 0.5,
    max_bad_answer_rate: float = 0.5,
    min_samples: int = 3,
) -> ModelVerdict:
    """Judge one model from its recent observations (all for the same model)."""
    obs = list(observations)
    if not obs:
        return ModelVerdict("", True, "", "No data yet.")
    model_id = obs[0].model_id
    if any(o.status_code in GONE_STATUS for o in obs[-2:]):
        return ModelVerdict(model_id, False, "gone", "Model looks retired or removed.")
    if len(obs) < min_samples:
        return ModelVerdict(model_id, True, "", "Not enough data yet.")
    error_rate = sum(not o.ok for o in obs) / len(obs)
    if error_rate >= max_error_rate:
        return ModelVerdict(model_id, False, "failing", f"{round(error_rate * 100)}% of calls failed.")
    bad = sum(o.ok and not o.answer_ok for o in obs) / len(obs)
    if bad >= max_bad_answer_rate:
        return ModelVerdict(model_id, False, "bad_answers", f"{round(bad * 100)}% of answers were bad.")
    times = [o.latency_ms for o in obs if o.ok and o.latency_ms is not None]
    if times and median(times) >= slow_ms:
        return ModelVerdict(model_id, False, "slow", f"Median reply {round(median(times))} ms.")
    return ModelVerdict(model_id, True, "", "Healthy.")


def judge_all(observations: Iterable[Observation], **limits: Any) -> list[ModelVerdict]:
    """Group observations by model and judge each, sorted by model id."""
    grouped: dict[str, list[Observation]] = {}
    for o in observations:
        grouped.setdefault(o.model_id, []).append(o)
    return [judge_model(rows, **limits) for _, rows in sorted(grouped.items())]


def safe_issue_type(verdict: ModelVerdict) -> str | None:
    """Map a bad verdict to the matching safe-rule issue type (see u/safe_rules.py)."""
    return {
        "gone": "model_down",
        "failing": "model_down",
        "slow": "model_slow",
        "bad_answers": "model_down",
    }.get(verdict.problem)
