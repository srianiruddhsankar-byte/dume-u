"""DUM-E patrol run (step 13): one full check, then publish the results.

Run with ``python -m dume.run_patrol --out <folder>``.

Until Gate A (step 16) ``jarvis_mode`` in config.yaml is ``fake``, so every
check runs against the built-in fake Jarvis and the real Jarvis is never
touched. ``live`` also needs the ``JARVIS_API_URL`` and ``DUME_TEST_API_KEY``
secrets. Exit code 1 means RED, so GitHub's own failure email alerts Sir too.
Web Push alerts (step 36) go out from ``bridge.notifier`` once the push secrets exist.
"""

import argparse
from collections.abc import Mapping
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from bridge.notifier import notify_after_patrol
from bridge.status_publisher import publish_status_report
from dume.inspector import (
    DEFAULT_LATENCY_THRESHOLDS,
    InspectionResult,
    load_config,
    run_core_synthetic_checks,
)
from dume.limits_checker import (
    check_android_build_status,
    check_key_expirations,
    check_usage_limits,
    gauge_summary,
    load_key_metadata,
)
from dume.self_health import check_self_health
from dume.weekly_digest import prune_old_files, update_weekly_health
from dume.tests.fake_jarvis import FakeJarvis

FAKE_BASE_URL = "https://jarvis.example.invalid"
LIVE_SECRETS = ("JARVIS_API_URL", "DUME_TEST_API_KEY")


def _load_models(base_dir: Path) -> list[dict[str, Any]]:
    models_path = base_dir / "bridge" / "models.json"
    if not models_path.is_file():
        return []
    models = json.loads(models_path.read_text(encoding="utf-8")).get("models", [])
    return models if isinstance(models, list) else []


def limits_for_gauges(config: Mapping[str, Any], base_dir: Path, today: date) -> dict[str, Any]:
    """Quota and key-date numbers published for the dashboard gauges (step 34)."""
    limits_cfg = config.get("limits_warning") or {}
    return gauge_summary(
        _load_models(base_dir),
        load_key_metadata(base_dir / "bridge" / "key_metadata.json"),
        today,
        warning_percent=int(limits_cfg.get("usage_warning_percent", 80)),
        critical_percent=int(limits_cfg.get("usage_critical_percent", 95)),
        key_warning_days=int(limits_cfg.get("key_expiry_warning_days", 7)),
    )


def check_limits(config: Mapping[str, Any], base_dir: Path, today: date) -> InspectionResult:
    """Quota and key-expiry warnings (no secrets read, only dates and counts)."""
    limits_cfg = config.get("limits_warning") or {}
    warnings = check_key_expirations(
        load_key_metadata(base_dir / "bridge" / "key_metadata.json"),
        warning_days=int(limits_cfg.get("key_expiry_warning_days", 7)),
        reference_date=today,
    )
    models = _load_models(base_dir)
    if models:
        warnings += check_usage_limits(
            models,
            warning_percent=int(limits_cfg.get("usage_warning_percent", 80)),
            critical_percent=int(limits_cfg.get("usage_critical_percent", 95)),
        )
    if not warnings:
        return InspectionResult("limits", True, detail="No limit or key warnings.")
    return InspectionResult("limits", False, detail=" ".join(w.message for w in warnings))


def check_android_build(config: Mapping[str, Any]) -> InspectionResult | None:
    """Latest Android build on the app repo, if one is configured (live mode only)."""
    android = config.get("android_build") or {}
    repo = str(android.get("repo") or "").strip()
    if not repo:
        return None
    build = check_android_build_status(repo, str(android.get("workflow_file") or "android.yml"))
    return InspectionResult("android-build", build.ok, detail=build.detail or build.conclusion)


def run_patrol(
    out_dir: Path | str,
    config_path: Path | str = Path("config.yaml"),
    environ: Mapping[str, str] | None = None,
    now: datetime | None = None,
    sleep_fn: Any = None,
    self_http_get: Any = None,
) -> str:
    """Run one patrol and return the overall status (GREEN, AMBER or RED)."""
    env = os.environ if environ is None else environ
    config = load_config(config_path)
    live = config.get("jarvis_mode") == "live"

    self_report = check_self_health(
        base_dir=Path(config_path).parent,
        required_env_vars=LIVE_SECRETS if live else (),
        http_get=self_http_get,
        environ=env,
    )

    thresholds = dict(DEFAULT_LATENCY_THRESHOLDS)
    if isinstance(config.get("latency_thresholds"), Mapping):
        thresholds.update(config["latency_thresholds"])

    extra: dict[str, Any] = {}
    if sleep_fn is not None:
        extra["sleep_fn"] = sleep_fn

    if live and not all(env.get(name) for name in LIVE_SECRETS):
        results = [InspectionResult("reachability", False, detail="Live mode but secrets missing.")]
    elif live:
        results = run_core_synthetic_checks(
            base_url=env["JARVIS_API_URL"],
            headers={"Authorization": f"Bearer {env['DUME_TEST_API_KEY']}"},
            thresholds=thresholds,
            **extra,
        )
    else:
        results = run_core_synthetic_checks(
            base_url=FAKE_BASE_URL,
            thresholds=thresholds,
            http_request=FakeJarvis(),
            **extra,
        )

    moment = now or datetime.now(timezone.utc)
    base_dir = Path(config_path).parent
    results.append(check_limits(config, base_dir, moment.date()))
    if live:
        android = check_android_build(config)
        if android is not None:
            results.append(android)

    paths = publish_status_report(
        results,
        base_dir=out_dir,
        now=moment,
        self_ok=self_report.healthy,
        limits=limits_for_gauges(config, base_dir, moment.date()),
    )

    keep_days = int((config.get("retention") or {}).get("reports_days", 30))
    prune_old_files(out_dir, moment, keep_days=keep_days)
    health = update_weekly_health(out_dir, moment)
    status = json.loads(paths["status"].read_text(encoding="utf-8"))
    status["weekly_reliability_pct"] = health["weekly_reliability_pct"]
    status["last_week_reliability_pct"] = health["last_week_reliability_pct"]
    paths["status"].write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")

    # Step 36: Web Push alerts. A push problem must never break the patrol itself.
    try:
        notify_after_patrol(out_dir, env, moment)
    except Exception as exc:
        print(f"Push alerts skipped ({type(exc).__name__}).")
    return str(status.get("overall_status", "RED"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one DUM-E patrol.")
    parser.add_argument("--out", default=".", help="Folder to write results into.")
    args = parser.parse_args()
    Path(args.out).mkdir(parents=True, exist_ok=True)
    status = run_patrol(args.out)
    print(f"DUM-E patrol finished: {status}")
    return 1 if status == "RED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
