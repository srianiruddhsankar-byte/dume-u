"""Tests for the outside watcher ping (step 37)."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from dume.outside_watcher import send_ping, valid_ping_url

NOW = datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc)
URL = "https://hc-ping.com/" + "0" * 8 + "-test"


def _status(tmp_path: Path, age_hours: float) -> Path:
    path = tmp_path / "latest_status.json"
    last = (NOW - timedelta(hours=age_hours)).isoformat()
    path.write_text(json.dumps({"dume_heartbeat": {"last_run_at": last}}))
    return path


class _Spy:
    def __init__(self, code: int = 200) -> None:
        self.code = code
        self.calls: list[str] = []

    def __call__(self, url: str) -> int:
        self.calls.append(url)
        return self.code


def test_fresh_status_pings(tmp_path: Path) -> None:
    spy = _Spy()
    result, _ = send_ping(_status(tmp_path, 0.1), {"DUME_HEARTBEAT_URL": URL}, NOW, spy)
    assert result == "sent"
    assert spy.calls == [URL]


def test_stale_status_does_not_ping(tmp_path: Path) -> None:
    spy = _Spy()
    result, _ = send_ping(_status(tmp_path, 6), {"DUME_HEARTBEAT_URL": URL}, NOW, spy)
    assert result == "stale"
    assert spy.calls == []


def test_missing_status_does_not_ping(tmp_path: Path) -> None:
    spy = _Spy()
    result, _ = send_ping(tmp_path / "nope.json", {"DUME_HEARTBEAT_URL": URL}, NOW, spy)
    assert result == "stale"
    assert spy.calls == []


def test_no_secret_is_silent_skip(tmp_path: Path) -> None:
    spy = _Spy()
    result, _ = send_ping(_status(tmp_path, 0.1), {}, NOW, spy)
    assert result == "skipped"
    assert spy.calls == []


def test_only_https_hc_ping_links_allowed(tmp_path: Path) -> None:
    assert valid_ping_url(URL)
    for bad in ("http://hc-ping.com/abc", "https://evil.example/abc", "https://hc-ping.com/",
                "https://hc-ping.com.evil.example/abc"):
        assert not valid_ping_url(bad)
    spy = _Spy()
    result, _ = send_ping(_status(tmp_path, 0.1), {"DUME_HEARTBEAT_URL": "https://evil.example/x"}, NOW, spy)
    assert result == "bad_url"
    assert spy.calls == []


def test_network_error_never_raises_and_hides_url(tmp_path: Path) -> None:
    def boom(url: str) -> int:
        raise OSError(url)

    result, message = send_ping(_status(tmp_path, 0.1), {"DUME_HEARTBEAT_URL": URL}, NOW, boom)
    assert result == "failed"
    assert "hc-ping" not in message


def test_bad_http_code_is_failed(tmp_path: Path) -> None:
    result, _ = send_ping(_status(tmp_path, 0.1), {"DUME_HEARTBEAT_URL": URL}, NOW, _Spy(404))
    assert result == "failed"


def test_patrol_workflow_pings_after_saving() -> None:
    wf = Path(".github/workflows/dume_patrol.yml").read_text()
    assert wf.index("git push origin status") < wf.index("dume.outside_watcher")
    assert "secrets.DUME_HEARTBEAT_URL" in wf
