# Changelog

## 2026-12-13
- Step 37a done by Sir: Healthchecks.io check is Up, `DUME_HEARTBEAT_URL` secret saved (P-001).

## 2026-12-11
- Fixed P-015: GitHub was dropping most scheduled patrol and watchdog runs. The hourly watchdog now starts the
  patrol itself when it is due (3.5 h) and still alerts if it stalls (4.5 h). A free outside cron (cron-job.org,
  step 37c) will start the watchdog every hour, so DUM-E no longer relies on GitHub's schedule. 169 tests pass.
- Fixed P-013: the dashboard page showed 404 because `dashboard_pages.yml` was not valid YAML, so it never
  deployed. New test checks every workflow file parses. 166 tests pass.

## 2026-12-10
- Step 37: outside watcher (`dume/outside_watcher.py`, P-001, U-016). After each patrol saves its results, it
  pings a free Healthchecks.io check, but only if `latest_status.json` is fresh. If GitHub or the patrol stalls,
  no ping arrives and Healthchecks.io emails Sir. Ping link only in the `DUME_HEARTBEAT_URL` secret (https
  hc-ping.com links only, never printed); silent until it exists. 165 tests pass.
- Step 36: Web Push alerts from the patrol (`bridge/notifier.py`, U-016, U-018). Alerts when a check breaks
  or recovers (6 h cooldown per check), one daily check-in after 08:00 IST and each new U suggestion
  (nothing runs until Sir approves). Silent until the `VAPID_PRIVATE_KEY` and `WEB_PUSH_SUBSCRIPTIONS` secrets
  exist; a push failure never breaks the patrol. New dependency `pywebpush`. 158 tests pass.
- Step 35: the dashboard installs as an app (U-016). `manifest.json`, icons, `sw.js` (opens offline, never caches
  status data), "Turn on alerts" button for Web Push and push alerts shown by the app. Web Push chosen over
  ntfy (P-006); iPad Home Screen hint (P-005). Public push key from repo variable `VAPID_PUBLIC_KEY`.
  146 tests pass.
- Step 34: dashboard gauges for limits and expiring keys (U-014). Patrol now publishes quota percents and key
  days left (`limits` in `latest_status.json`, dates and counts only); home page gets a bottom box strip
  (health, free AI quotas, key expiry, latency, pending PR) and alerts for 80% use or a key date within
  7 days. Real usage counts wait for U (P-014). 141 tests pass.
- Step 33: read-only dashboard in `dashboard/` (home, Jarvis, DUM-E and U pages, run reports, changelogs, pending
  U PRs) published by `dashboard_pages.yml` to GitHub Pages. GET only from public sanitized files; the name
  shown instead of "Sir" stays on the device. 136 tests pass.
- Step 32a: free AI clients `bridge/ai_clients.py` for Gemini, Groq and OpenRouter (U-020). Keys only from
  `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`; backup model on failure; plugs into the code surgeon.
  Fake HTTP only. 130 tests pass.

## 2026-12-09
- Steps 31 and 32: proactive suggestions `u/suggestions.py` (suggestions only) and four weekly changelogs
  `u/changelogs.py`. Removed the unused changelog stub from `bridge/status_publisher.py`. 119 tests pass.
  U section (steps 19-32) now built against fakes; going live waits for step 20, the AI keys and Gate A.
- Step 30: auto undo `u/rollback_guard.py` (spots a health drop after a merge, opens a revert PR for Sir).
  PR client can now delete files and refuses any merge route. Fake GitHub only. 114 tests pass.
- Step 29: fix PR client `bridge/jarvis_pr_client.py` and full flow `u/fix_pipeline.py` (report always written;
  only approved, tested fixes become PRs; U cannot merge). Fake GitHub only. 108 tests pass.
- Steps 27 and 28: code surgeon `u/code_surgeon.py` (one failing file in, small diff out, second AI reviews, tests
  rerun, max 3 tries then escalate). Tested with fake AIs only. 96 tests pass.
- Steps 25 and 26: `u/limit_guard.py` (advises moving to the next free model before a limit) and
  `u/model_watch.py` (flags gone, failing, slow or bad-answer models). Advice only. 87 tests pass.
- Steps 23 and 24: `u/models.py` (free-model order, allowlist aware) and `u/safe_rules.py` (safe-fix allowlist,
  kill switch, cooldown, escalate). Decisions only, no actions yet. Model names still placeholders (P-008). 79 tests pass.
- Step 22: mistake inbox `dume/mistake_inbox.py` turns inbox items into regression tests (fake Jarvis inbox
  added to tests). 70 tests pass. Real inbox waits for Gate A.
- Step 21: U action log `u/action_log.py` (`logs/u_actions.jsonl`, plain fix reports in `reports/u/`: what broke,
  where, what changed, reviewer, tests, tries). Sanitized, path-guarded. 64 tests pass.
- Step 19: U safety rails. `u/safety.py` kill switch (`paused: true`, or a missing config, stops all U jobs)
  and protected paths (`dume/**`, U's own guard and rollback files, key dates, `config.yaml`, workflows).
  New `u-guard` CI job fails any PR from a `u/` branch that touches them. 58 tests pass.

## 2026-12-09
- Step 3: Sir protected `main` (PR required, tests + secret scan must pass). First patrol ran GREEN on GitHub.
  Phase 1 is done up to Gate A.

## 2026-12-08
- Steps 14 and 15: watchdog (`dume/watchdog.py`, hourly `dume_watchdog.yml`, keeps schedules on), weekly
  score + 30-day pruning (`dume/weekly_digest.py`), limits check in every patrol (P-012). 37 tests pass.
- Logged idea U-019 (DUM-E that learns by itself, on hold).
- Step 13: patrol runner `dume/run_patrol.py` and `dume_patrol.yml` (fake Jarvis until Gate A). 31 tests pass.
  Logged P-011.
- Step 12: report writer `bridge/status_publisher.py` writes `latest_status.json`, `logs/dume_runs.jsonl` and
  a plain report in `reports/dume/`, all sanitized. 29 tests pass.
- Steps 1, 2 and 5: kill switch flag `paused: false`, shared leak guard `dume/sanitize.py`, gitleaks settings,
  fake Jarvis for tests; every DUM-E request now sends `X-Dume-Test-Run: true` (P-009). 26 tests pass.
  Sir added CI file `ci.yml`; steps 1 and 2 done. Logged P-010 (route names to map at Gate A).
- Audited the Antigravity build: DUM-E checks, self health, limits and mistake compiler built (17 tests pass).
- Marked roadmap steps 4 and 6-11 done, and partly done items; U and bridge files are stubs only.
- Added `.gitignore`. Logged problems P-006..P-008. Idea statuses now match the roadmap.

## 2026-12-07
- Made the roadmap step-by-step (steps 1-42, one PR each) with a Jarvis connection gate.
- Logged known problems P-001..P-005.
- Set up tracking files and logged ideas U-001..U-018 (moved from the Jarvis repo).
