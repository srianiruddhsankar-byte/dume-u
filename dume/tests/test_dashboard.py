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
    assert "connect-src 'self' https://raw.githubusercontent.com https://api.github.com;" in HTML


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


# ---------- step 35: installable app ----------
import json

SW = (DASH / "sw.js").read_text(encoding="utf-8")


def test_manifest_is_valid_and_local():
    manifest = json.loads((DASH / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone"
    assert manifest["start_url"].startswith("./") and manifest["scope"] == "./"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    for icon in manifest["icons"]:
        assert (DASH / icon["src"]).is_file(), icon["src"]
    assert '<link rel="manifest" href="manifest.json">' in HTML


def test_service_worker_caches_only_the_page_files():
    for ref in re.findall(r"'([\w./-]+\.(?:html|css|js|json|png))'", SW):
        assert (DASH / ref).is_file(), ref
    # Status data from GitHub must never be served from an old cache.
    assert "self.location.origin" in SW
    assert "https://" not in SW
    assert "navigator.serviceWorker.register('sw.js')" in APP


def test_service_worker_is_read_only():
    lowered = SW.lower()
    for word in ("token", "authorization", "cookie", "post", "importscripts", "fetch(req, {"):
        assert word not in lowered, word
    for risky in ("innerHTML", "eval(", "new Function"):
        assert risky not in SW, risky


def test_push_alerts_show_text_only_and_stay_in_the_app():
    assert "addEventListener('push'" in SW and "showNotification" in SW
    # Alert text is cut to size and a tap can only open a page inside this app.
    assert ".slice(0, 300)" in SW and "self.registration.scope" in SW
    assert "userVisibleOnly: true" in APP


def test_public_push_key_comes_from_a_repo_variable():
    assert json.loads((DASH / "push.json").read_text(encoding="utf-8")) == {"vapid_public_key": ""}
    workflow = (DASH.parent / ".github/workflows/dashboard_pages.yml").read_text(encoding="utf-8")
    assert "vars.VAPID_PUBLIC_KEY" in workflow and "secrets." not in workflow


def test_every_workflow_file_is_valid_yaml():
    """A bad workflow file runs no jobs and fails silently (the dashboard never deployed)."""
    import yaml

    for path in (DASH.parent / ".github/workflows").glob("*.yml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict) and "jobs" in data, path.name
