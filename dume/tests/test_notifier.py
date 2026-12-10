"""Tests for Web Push alerts (step 36). Fake devices and a fake push service only."""

import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from bridge import notifier
from bridge.notifier import Alert, load_subscriptions, notify_after_patrol, plan_alerts, send_alert

# 07:00 IST, before the daily check-in hour.
NOW = datetime(2026, 12, 10, 1, 30, tzinfo=timezone.utc)
NO_CHECKIN = {"checkin_hour": 24}  # keeps the daily check-in out of tests about other alerts


def _sub(n: int = 1) -> dict:
    return {"endpoint": f"https://push.example.invalid/{n}", "keys": {"p256dh": f"p{n}", "auth": f"a{n}"}}


def _env(*subs: dict) -> dict:
    # Built at runtime so the secret scan never sees a key-shaped literal.
    return {"VAPID_PRIVATE_KEY": "fake-" + "vapid", "WEB_PUSH_SUBSCRIPTIONS": json.dumps(list(subs or [_sub()]))}


def _status(overall: str = "GREEN", failed: dict | None = None, self_ok: bool = True) -> dict:
    checks = {"api_reachable": {"ok": True}, "notes": {"ok": True}, "quick_qa": {"ok": True}}
    for name, detail in (failed or {}).items():
        checks[name] = {"ok": False, "detail": detail}
    return {"overall_status": overall, "checks": checks, "dume_heartbeat": {"dume_self_ok": self_ok},
            "morning_line": "All systems green.", "weekly_reliability_pct": 97.6}


class Recorder:
    def __init__(self, fail_on: set[str] | None = None) -> None:
        self.calls: list[tuple[dict, dict, str]] = []
        self.fail_on = fail_on or set()

    def __call__(self, sub, payload, key, claims):
        if sub["endpoint"] in self.fail_on:
            raise RuntimeError(f"gone {sub['endpoint']} {key}")
        self.calls.append((sub, json.loads(payload), claims["sub"]))


def test_subscriptions_accept_list_single_and_pasted_codes() -> None:
    assert len(load_subscriptions(json.dumps([_sub(1), _sub(2)]))) == 2
    assert len(load_subscriptions(json.dumps(_sub(1)))) == 1
    assert len(load_subscriptions(json.dumps(_sub(1)) + "\n\n" + json.dumps(_sub(2)) + ",")) == 2
    bad = {"endpoint": "http://not-https.invalid", "keys": {"p256dh": "p", "auth": "a"}}
    assert load_subscriptions(json.dumps([bad, {"endpoint": "https://x.invalid"}, "junk"])) == []
    assert load_subscriptions("") == [] and load_subscriptions("not json") == []


def test_nothing_sent_or_saved_until_push_is_set_up(tmp_path: Path) -> None:
    (tmp_path / "latest_status.json").write_text(json.dumps(_status("RED", {"api_reachable": "down"})))
    rec = Recorder()
    assert notify_after_patrol(tmp_path, {}, NOW, sender=rec) == 0
    assert notify_after_patrol(tmp_path, {"VAPID_PRIVATE_KEY": "x"}, NOW, sender=rec) == 0
    assert rec.calls == [] and not (tmp_path / notifier.STATE_PATH).exists()


def test_send_reaches_every_device_and_one_bad_device_does_not_stop_others(capsys) -> None:
    rec = Recorder(fail_on={"https://push.example.invalid/1"})
    env = _env(_sub(1), _sub(2)) | {"GITHUB_REPOSITORY": "owner/dume-u"}
    assert send_alert(Alert("t", "b"), env, sender=rec) == 1
    assert rec.calls[0][2] == "https://github.com/owner/dume-u"
    out = capsys.readouterr().out
    assert "device 1 failed" in out and "push.example" not in out and "vapid" not in out


def test_payload_is_sanitized_and_short(monkeypatch) -> None:
    monkeypatch.setenv("DUME_PRIVATE_NAMES", "Zorblat")
    data = json.loads(Alert("Hi Zorblat", "mail me@example.com " + "x" * 400).payload())
    assert "Zorblat" not in data["title"] and "Sir" in data["title"]
    assert "me@example.com" not in data["body"] and len(data["body"]) <= 300


def test_pass_to_fail_alerts_once_then_recovery() -> None:
    alerts, state = plan_alerts(_status("AMBER", {"quick_qa": "slow"}), {}, NOW, **NO_CHECKIN)
    assert [a.tag for a in alerts] == ["dume-fail"]
    assert "Quick Q&A failed: slow" in alerts[0].body and "needs a look" in alerts[0].title

    # Still failing on the next patrol: no repeat.
    alerts, state = plan_alerts(_status("AMBER", {"quick_qa": "slow"}), state, NOW + timedelta(hours=4), **NO_CHECKIN)
    assert alerts == []

    alerts, state = plan_alerts(_status("GREEN"), state, NOW + timedelta(hours=8), **NO_CHECKIN)
    assert [a.title for a in alerts] == ["DUM-E: all green again"]
    assert "Quick Q&A" in alerts[0].body and state["alerted"] == []

    # Green stays quiet.
    alerts, _ = plan_alerts(_status("GREEN"), state, NOW + timedelta(hours=9), **NO_CHECKIN)
    assert alerts == []


def test_flapping_check_respects_6_hour_cooldown() -> None:
    _, state = plan_alerts(_status("AMBER", {"notes": "x"}), {}, NOW, **NO_CHECKIN)
    _, state = plan_alerts(_status("GREEN"), state, NOW + timedelta(hours=1), **NO_CHECKIN)
    alerts, state = plan_alerts(_status("AMBER", {"notes": "x"}), state, NOW + timedelta(hours=2), **NO_CHECKIN)
    assert alerts == []  # within 6 hours of the last broken alert
    alerts, _ = plan_alerts(_status("AMBER", {"notes": "x"}), state, NOW + timedelta(hours=6, minutes=1), **NO_CHECKIN)
    assert [a.tag for a in alerts] == ["dume-fail"]


def test_red_and_dume_itself_down() -> None:
    alerts, _ = plan_alerts(_status("RED", {"api_reachable": "timeout"}, self_ok=False), {}, NOW, **NO_CHECKIN)
    assert alerts[0].title == "DUM-E: something is broken"
    assert "Jarvis reachable failed: timeout" in alerts[0].body and "DUM-E itself failed" in alerts[0].body


def test_daily_check_in_once_after_8am_ist() -> None:
    morning = datetime(2026, 12, 10, 2, 47, tzinfo=timezone.utc)  # 08:17 IST patrol
    alerts, state = plan_alerts(_status("GREEN"), {}, morning)
    assert [a.title for a in alerts] == ["DUM-E daily check-in"]
    assert "All systems green." in alerts[0].body and "98%" in alerts[0].body
    alerts, state = plan_alerts(_status("GREEN"), state, morning + timedelta(hours=4))
    assert alerts == []
    alerts, _ = plan_alerts(_status("GREEN"), state, morning + timedelta(days=1))
    assert [a.title for a in alerts] == ["DUM-E daily check-in"]


def test_new_u_suggestions_alert_once_and_say_nothing_runs() -> None:
    sugs = [{"kind": "slow_tool", "text": "Notes tool is slow."}, {"kind": "repeated_ask", "text": "Weather asked 5 times."}]
    alerts, state = plan_alerts(_status("GREEN"), {}, NOW, suggestions=sugs, **NO_CHECKIN)
    assert [a.tag for a in alerts] == ["u-suggestion"]
    assert "Notes tool is slow. (+1 more)" in alerts[0].body and "until you approve" in alerts[0].body
    alerts, _ = plan_alerts(_status("GREEN"), state, NOW, suggestions=sugs, **NO_CHECKIN)
    assert alerts == []


def test_notify_after_patrol_sends_and_saves_state(tmp_path: Path) -> None:
    (tmp_path / "latest_status.json").write_text(json.dumps(_status("RED", {"api_reachable": "down"})))
    sug = tmp_path / notifier.SUGGESTIONS_PATH
    sug.parent.mkdir(parents=True)
    sug.write_text(json.dumps({"suggestions": [{"kind": "faster_model", "text": "Try a faster model."}]}))
    rec = Recorder()
    assert notify_after_patrol(tmp_path, _env(), NOW, sender=rec) == 2
    assert [c[1]["tag"] for c in rec.calls] == ["dume-fail", "u-suggestion"]
    state = json.loads((tmp_path / notifier.STATE_PATH).read_text())
    assert state["alerted"] == ["api_reachable"]
    assert "vapid" not in json.dumps(state) and "push.example" not in json.dumps(state)
    # Next patrol (11:00 IST), same failure: no repeat, only the daily check-in.
    assert notify_after_patrol(tmp_path, _env(), NOW + timedelta(hours=4), sender=rec) == 1
    assert rec.calls[-1][1]["tag"] == "dume-checkin"


def test_patrol_still_finishes_if_push_breaks(tmp_path: Path, monkeypatch) -> None:
    from dume import run_patrol as rp

    def boom(*_a, **_k):
        raise RuntimeError("push service down")

    monkeypatch.setattr(rp, "notify_after_patrol", boom)
    assert rp.run_patrol(tmp_path / "out", config_path="config.yaml", environ=_env(), now=NOW,
                         sleep_fn=lambda _s: None) in {"GREEN", "AMBER", "RED"}


def test_real_web_push_encryption_with_fake_push_service(monkeypatch) -> None:
    """End to end through pywebpush: real VAPID signing and encryption, fake HTTP."""
    pywebpush = pytest.importorskip("pywebpush")
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    server_key = ec.generate_private_key(ec.SECP256R1())
    private_raw = server_key.private_numbers().private_value.to_bytes(32, "big")
    device_key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    sub = {"endpoint": "https://push.example.invalid/real", "keys": {"p256dh": b64(device_key), "auth": b64(b"0" * 16)}}

    posted = {}

    class Resp:
        status_code = 201
        text = ""
        headers: dict = {}

    def fake_post(url, data=None, headers=None, timeout=None, **_kw):
        posted.update(url=url, headers=headers, body=data)
        return Resp()

    monkeypatch.setattr(pywebpush.requests, "post", fake_post)
    env = {"VAPID_PRIVATE_KEY": b64(private_raw), "WEB_PUSH_SUBSCRIPTIONS": json.dumps([sub])}
    assert send_alert(Alert("DUM-E", "Test alert"), env) == 1
    assert posted["url"] == sub["endpoint"]
    assert posted["headers"]["content-encoding"] == "aes128gcm"
    assert posted["headers"]["authorization"].startswith("vapid t=")
    assert b"Test alert" not in posted["body"]  # encrypted on the wire
