# Problems (P-xxx)

Known problems to solve, from the blueprint. Next free: P-016.

- **P-001 · Scheduled runs can be late or stop**: GitHub cron runs can be delayed, and a stalled DUM-E
  would go unnoticed. Fix: watchdog with a 4.5 h grace, plus an outside uptime watcher.
  - Status: Done (watchdog step 14; outside watcher step 37, live once Sir adds `DUME_HEARTBEAT_URL`) · Roadmap: steps 14, 37
- **P-002 · GitHub turns off schedules after 60 days without activity**: Fix: DUM-E's regular sanitized
  commits keep the repo active; the watchdog alerts if schedules stop.
  - Status: Built (step 14: watchdog re-enables both schedules hourly); confirm after 60 days · Roadmap: step 14
- **P-003 · Gemini doesn't report usage**: its gauge must be estimated from DUM-E's own request count.
  - Status: Open (estimator built in step 11; needs U's own request count) · Roadmap: steps 11, 25
- **P-004 · Jarvis has no test routes yet**: today it only has `/chat`. Stage 0 in the Jarvis repo adds
  the test key, test tag, cleanup and mistake inbox. Only after Sir says connect.
  - Status: Open · Roadmap: step 17
- **P-005 · iPad push needs a Home Screen install**: Web Push on iPad only works after the dashboard is
  added to the Home Screen once. Fix: the app is installable and "Turn on alerts" tells iPad users to add
  it to the Home Screen first.
  - Status: Done (step 35)
- **P-006 · Two alert apps planned**: `config.yaml` and the `bridge/notifier.py` stub use ntfy (as in U-016),
  but the roadmap plans Web Push from the PWA. Sir picked Web Push (no extra app); config and stub switched.
  - Status: Done (step 35; sending is step 36)
- **P-007 · No `.gitignore`**: Mac and Python leftovers (`.DS_Store`, `__pycache__`, `.pytest_cache`) would have
  been pushed. Fix: `.gitignore` added (secrets, Python leftovers, Mac files).
  - Status: Done (2026-12-08) · Roadmap: step 1
- **P-008 · Placeholder model names**: `bridge/models.json` uses made-up IDs (`gemini-free-coder`,
  `qwen-free-reviewer`, `groq-free-fallback`). Swap in real free model IDs from Jarvis's allowlist.
  `key_metadata.json` had a made-up expiry date too; set to null until real keys exist (step 20).
  - Status: Open (selection logic built in step 23, AI clients in step 32a; names still need Sir) · Roadmap: steps 23, 32a
- **P-009 · Wrong test header**: DUM-E sent `X-Dume-Test-Prefix` instead of the blueprint's `X-Dume-Test-Run: true`,
  and the health check sent no headers. Fix: every DUM-E request now carries `X-Dume-Test-Run: true`.
  - Status: Done (2026-12-08) · Roadmap: steps 5, 6
- **P-010 · Jarvis route names are guesses**: DUM-E uses `/qa` (blueprint says `/ask`) and creates test items
  directly, while the blueprint wants checks sent as sentences through `/chat` first. Map the real routes in
  `config.yaml` once Stage 0 exists.
  - Status: Open · Roadmap: steps 17, 18
- **P-011 · Do `status` branch commits keep schedules alive?**: patrol results go to a separate `status`
  branch (main is PR-only). Not sure this counts as activity for the 60-day rule (P-002), so the
  watchdog also re-enables the schedules. Confirm in February 2027.
  - Status: Open (covered by the watchdog) · Roadmap: step 14
- **P-012 · Android build and limits checks not in the patrol yet**: built (steps 10, 11) but `run_patrol.py`
  doesn't call them, so they don't show in `latest_status.json`. Fix: limits run every patrol; Android build
  runs in live mode once `android_build.repo` is set in `config.yaml` (Gate A).
  - Status: Done (2026-12-08) · Roadmap: step 14
- **P-014 · Quota gauges have no real usage numbers yet**: the AI clients count calls only in memory and
  `bridge/models.json` has no daily counts, so the quota gauges say "No use yet". Fix once U is live: U saves
  its daily call counts (counts only) where the patrol can read them.
  - Status: Open · Roadmap: step 34a
- **P-013 · Dashboard never deployed (404)**: `dashboard_pages.yml` had a `run:` line with `: ` inside an unquoted
  value (added in step 35), so GitHub could not read the file and ran no jobs. Fixed by making it a block (`run: |`);
  a test now checks every workflow file is valid YAML. (Sir, 11 Dec 2026)
  - Status: Done (2026-12-11) · Roadmap: step 33
- **P-015 · GitHub drops most scheduled runs**: from 9 to 11 Dec 2026 the 4-hourly patrol ran only 3 times
  in about 34 h, and the hourly watchdog also only 3 times (each failing, rightly, because the patrol was
  late). GitHub's schedule is best effort and drops runs when busy. Fix: the watchdog now starts the patrol
  itself when it is due (3.5 h), and a free outside cron (cron-job.org) starts the watchdog every hour
  through `workflow_dispatch`, so DUM-E no longer depends on GitHub's schedule. (Sir, 11 Dec 2026)
  - Status: Done (2026-12-11; live once Sir sets up step 37c) · Roadmap: steps 37b, 37c
