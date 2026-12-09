"""Tests for the mistake inbox (step 22)."""

from dume.mistake_inbox import parse_mistake, process_inbox
from dume.tests.fake_jarvis import FakeJarvis

BASE = "https://jarvis.example.invalid"


def _item(i="M-1", **kw):
    base = {"id": i, "target": "reminders", "summary": "Wrong time", "expected": "9am", "observed": "9pm"}
    base.update(kw)
    return base


def test_inbox_becomes_tests_and_is_marked_done(tmp_path):
    fake = FakeJarvis(mistakes=[_item("M-1"), _item("M-2")])
    result = process_inbox(BASE, {}, tmp_path, fake)
    assert len(result["written"]) == 2 and result["skipped"] == 0 and not result["error"]
    assert (tmp_path / "test_regression_m_1.py").is_file()
    assert fake.done_mistakes == ["M-1", "M-2"] and fake.mistakes == []


def test_private_data_is_scrubbed_in_generated_test(tmp_path):
    fake = FakeJarvis(mistakes=[_item(summary="Mail me at a@b.com about it")])
    process_inbox(BASE, {}, tmp_path, fake)
    text = (tmp_path / "test_regression_m_1.py").read_text()
    assert "a@b.com" not in text and "REDACTED_EMAIL" in text


def test_bad_items_are_skipped_not_fatal(tmp_path):
    fake = FakeJarvis(mistakes=[{"id": "", "target": "x"}, _item("M-3")])
    result = process_inbox(BASE, {}, tmp_path, fake)
    assert result["skipped"] == 1 and len(result["written"]) == 1


def test_unreachable_or_broken_inbox_writes_nothing(tmp_path):
    for fake in (FakeJarvis(down=True), FakeJarvis(broken_paths={"/mistakes/inbox"})):
        result = process_inbox(BASE, {}, tmp_path, fake)
        assert result["written"] == [] and result["error"]
    assert list(tmp_path.iterdir()) == []


def test_routes_can_be_remapped_in_config(tmp_path):
    fake = FakeJarvis(mistakes=[_item()])
    process_inbox(BASE, {"routes": {"mistake_inbox": "/other"}}, tmp_path, fake)
    assert ("GET", "/other") in fake.calls


def test_parse_requires_core_fields():
    import pytest
    with pytest.raises(ValueError):
        parse_mistake({"id": "1"})
