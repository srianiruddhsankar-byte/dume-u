"""Step 33: the dashboard stays read-only, private and self-contained."""

from pathlib import Path
import re

DASH = Path(__file__).resolve().parents[2] / "dashboard"
APP = (DASH / "app.js").read_text(encoding="utf-8")
HTML = (DASH / "index.html").read_text(encoding="utf-8")
ALL_TEXT = APP + HTML + (DASH / "style.css").read_text(encoding="utf-8")


def test_files_referenced_by_the_page_exist():
    for ref in re.findall(r'(?:src|href)="([^"#:]+)"', HTML):
        assert (DASH / ref).is_file(), ref
    for ref in re.findall(r"'(img/[\w.-]+)'", APP):
        assert (DASH / ref).is_file(), ref


def test_no_third_party_scripts_styles_or_fonts():
    assert not re.search(r'<(script|link)[^>]+(src|href)="https?://', HTML)
    assert "@import" not in ALL_TEXT and "fonts.googleapis" not in ALL_TEXT


def test_only_reads_from_github_public_hosts():
    hosts = set(re.findall(r"https://([\w.-]+)", APP))
    assert hosts <= {"raw.githubusercontent.com", "api.github.com", "github.com", "www.w3.org"}
    assert "connect-src https://raw.githubusercontent.com https://api.github.com;" in HTML


def test_read_only_no_tokens_no_writes():
    lowered = APP.lower()
    for word in ("authorization", "token", "method:", "post", "put(", "delete", "cookie"):
        assert word not in lowered, word
    assert "credentials: 'omit'" in APP


def test_fetched_text_is_never_html():
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert risky not in APP, risky


def test_name_stays_on_the_device():
    assert "localStorage" in APP
    # Only the word "Sir" is ever written in the page files.
    assert "Ani" not in ALL_TEXT
