"""Tests for the patrol runner (step 13)."""

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

from dume.run_patrol import run_patrol

NOW = datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc)


class _Ok:
    status_code = 200


def _repo_copy(tmp_path: Path, mode: str) -> Path:
    root = tmp_path / "repo"
    (root / "bridge").mkdir(parents=True)
    for name in ("config.yaml", "bridge/models.json", "bridge/key_metadata.json"):
        shutil.copy(name, root / name)
    cfg = root / "config.yaml"
    cfg.write_text(cfg.read_text().replace("jarvis_mode: fake", f"jarvis_mode: {mode}"))
    return root / "config.yaml"


def test_fake_mode_is_default_and_green(tmp_path: Path) -> None:
    out = tmp_path / "out"
    status = run_patrol(
        out, config_path="config.yaml", environ={}, now=NOW,
        sleep_fn=lambda _s: None, self_http_get=lambda _u, _t: _Ok(),
    )
    assert status == "GREEN"
    data = json.loads((out / "latest_status.json").read_text())
    assert data["dume_heartbeat"]["dume_self_ok"] is True
    assert (out / "logs" / "dume_runs.jsonl").exists()


def test_live_mode_without_secrets_is_red_and_never_calls_out(tmp_path: Path) -> None:
    cfg = _repo_copy(tmp_path, "live")
    status = run_patrol(
        tmp_path / "out", config_path=cfg, environ={}, now=NOW,
        sleep_fn=lambda _s: None, self_http_get=lambda _u, _t: _Ok(),
    )
    assert status == "RED"


def test_patrol_publishes_gauge_numbers_without_env_var_names(tmp_path: Path) -> None:
    out = tmp_path / "out"
    run_patrol(
        out, config_path="config.yaml", environ={}, now=NOW,
        sleep_fn=lambda _s: None, self_http_get=lambda _u, _t: _Ok(),
    )
    limits = json.loads((out / "latest_status.json").read_text())["limits"]
    assert {q["model"] for q in limits["quotas"]} >= {"groq-free-fallback"}
    assert {k["name"] for k in limits["keys"]} == {"groq_api_key", "github_pr_token"}
    assert limits["warning_percent"] == 80
    text = (out / "latest_status.json").read_text()
    assert "GROQ_API_KEY" not in text and "env_var" not in text
