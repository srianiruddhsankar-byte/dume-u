# Next

Queued in build order. Start only after the section before is done, or when Sir asks.
Audit 2026-12-08: Antigravity added stub files (no working code) for `u/`, `bridge/jarvis_pr_client.py`,
`bridge/notifier.py`, `bridge/status_publisher.py`. Steps stay open until really built.

## 2. U (mechanic)
- [x] 19. U safety rails first: `u/` blocked from `dume/**`, `u/rollback_guard.py`,
       `bridge/key_metadata.json`, `.github/workflows/**` (CI check fails any PR that touches them);
       kill switch (`paused: true` stops all U jobs). (U-001, U-007)
       Built: `u/safety.py` (protected list also covers `config.yaml`, `.gitleaks.toml` and the guard itself;
       missing or broken config counts as paused) + `u/guard_check.py`, run by the `u-guard` CI job on
       every PR from a `u/` branch. 58 tests pass.
- [ ] 20. Sir: `JARVIS_PR_TOKEN` fine-grained token, Jarvis repo only, Contents + Pull requests,
       no admin, no merge bypass; Jarvis `main` protected so only Sir merges. (U-008)
- [x] 21. U action log `logs/u_actions.jsonl` + U report format in `reports/u/`. (U-009)
       Built: `u/action_log.py` (`log_action`, `read_log`, `FixReport`, `write_fix_report`); everything sanitized,
       writes checked by the step 19 guard, logging still works while paused. 64 tests pass.
- [x] 22. Mistake log: pull "that's wrong, Jarvis" cases from the inbox, scrub to placeholders,
       turn each into a test in `dume/tests/generated/`. Real inbox needs Gate A. (U-003)
       Built: `dume/mistake_inbox.py` (fetch, skip bad items, scrub, compile, mark done) tested against the
       fake Jarvis inbox; route names in `config.yaml` `routes` (guesses until Stage 0, P-010). 70 tests pass.
- [x] 23. `bridge/models.json` free-model order (Jarvis only accepts models on its own allowlist). (U-006)
       Built: `u/models.py` (validates the file, `pick_model` by role, skips disabled, off-allowlist and
       used-up models). Model names are still placeholders until Sir picks real ones (P-008).
- [x] 24. Safe rules: switch to a backup model, retry a failed reminder; cooldown per issue. (U-007)
       Built: `u/safe_rules.py` decides only (never acts): safe-rule allowlist, kill switch, per-issue cooldown
       read from `logs/u_actions.jsonl`, backup model from step 23, else escalate. 79 tests pass.
- [x] 25. Limit guard: spread work across free models before a limit is hit. (U-006, U-014)
       Built: `u/limit_guard.py` (`plan_moves`: advises a move at the warning percent; advice only).
- [x] 26. Watch the free AIs: move off a model that gets slow, bad or shut down. (U-013)
       Built: `u/model_watch.py` (verdicts: gone, failing, slow, bad answers; maps to the step 24 safe rules).
       87 tests pass. Real observations come once the AIs are connected.
- [x] 27. Code surgeon: minimal-diff fix on a branch in the Jarvis repo, only the failing file sent. (U-008)
       Built: `u/code_surgeon.py` loop for one failing file: only that file + failure summary go to the coder,
       diff must be under 40 changed lines, protected paths refused. AI and test runner are plugged in as
       functions, so it is tested with fakes only.
- [x] 28. Second free AI reviews the fix; DUM-E reruns all tests; max 3 tries, then hand to Claude. (U-008)
       Built in the same module: reviewer must APPROVE, tests must pass, reasons feed the next try, max 3 then
       `escalated`. 96 tests pass. Real AIs plug in after the AI setup step.
- [x] 29. Fix PR with a plain end report; Sir merges or bins it. U never merges. (U-008, U-009)
       Built: `bridge/jarvis_pr_client.py` (new `u/` branch, write files, open PR; no merge call exists; token
       from `JARVIS_PR_TOKEN`, never logged) + `u/fix_pipeline.py` (kill switch, cooldown, surgeon, report, log,
       PR). Tested with a fake GitHub. 108 tests pass. Real use needs step 20's token and Gate A.
- [x] 30. Auto undo: if health drops after a merge, U opens a revert PR and alerts Sir. (U-012)
       Built: `u/rollback_guard.py` (health drop = GREEN before merge, then RED or two non-GREEN runs in the
       window) opens a `u/revert-...` PR that restores the old files; the GitHub helper refuses any merge route.
       Alert to Sir: notifier ready (step 36), hooked up with U's jobs in step 36a. 114 tests pass.
- [x] 31. Proactive suggestions: faster model, slow tool, repeated ask; suggestions only. (U-018)
       Built: `u/suggestions.py` (faster model, slow tool, repeated ask) writes `updates/u_suggestions.json`.
       Suggestions only; each new one is pushed to Sir (step 36).
- [x] 32. Four weekly changelogs in `updates/` (Jarvis, DUM-E, U, fixes). (U-015)
       Built: `u/changelogs.py` (four files `updates/changelog_*.md` from DUM-E and U logs; Jarvis list is
       passed in). Not scheduled yet: a U job runs it once U goes live after Gate A. 119 tests pass.
- [x] 32a. AI clients: Gemini, Groq and OpenRouter callers for the code surgeon, keys from Secrets only. (U-020)
       Built: `bridge/ai_clients.py` (`ask` one model, `ModelCaller` picks by role and moves to a backup model on
       failure; errors carry no key or reply body). Fake HTTP only; 130 tests pass. Live use needs the keys,
       real model names (P-008) and Gate A.

## 3. PWA dashboard with push alerts
- [x] 33. Read-only dashboard on GitHub Pages: status, health %, reports, changelogs. Sanitized,
       shows "Sir" only on the device. (U-016)
       Built: `dashboard/` (home + Jarvis, DUM-E and U pages, report viewer; Sir's robot images) and
       `dashboard_pages.yml`. Reads the public `status` branch and `main` files at load; GET only, no keys,
       fetched text never becomes HTML; a name typed on the device stays in that browser. 136 tests pass.
       Sir: turn on Pages once (Settings, Pages, Source: GitHub Actions).
- [x] 34. Gauges for limits and expiring keys. (U-014)
       Built: the patrol publishes quota percents and key days left in `latest_status.json` (`limits`, no env
       var names); the home page has a box strip (health gauge, free AI quotas, key expiry gauge, latency,
       pending PR) and alerts at 80% use or 7 days before a key date. 141 tests pass.
- [ ] 34a. Feed real daily usage counts into the quota gauges once U is live. (P-014)
- [x] 35. Installable PWA (`manifest.json`, `sw.js`) with Web Push ready. (U-016, P-005, P-006)
       Built: app icons, offline page shell (status data never cached), "Turn on alerts" button that
       gives a device code to copy, push alerts shown by `sw.js`. Public key comes from repo variable
       `VAPID_PUBLIC_KEY` at deploy. 146 tests pass.
- [ ] 35b. Sir: make VAPID keys, add `VAPID_PUBLIC_KEY` (variable), `VAPID_PRIVATE_KEY` and
       `WEB_PUSH_SUBSCRIPTIONS` (secrets), install the app on each device. (P-006)
- [x] 36. `bridge/notifier.py`: Web Push from Actions on PASS to FAIL and recovery only, 6 h cooldown;
       check-ins, breakages and fix suggestions (fixes run only after Sir approves). (U-016, U-018)
       Built: the patrol sends alerts when a check breaks or recovers (each check at most once per 6 h),
       a daily check-in (first patrol after 08:00 IST) and each new U suggestion. Uses `pywebpush` with
       secrets `VAPID_PRIVATE_KEY` and `WEB_PUSH_SUBSCRIPTIONS`; does nothing until they exist and never
       breaks the patrol. State in `logs/notify_state.json` on the status branch. 158 tests pass.
- [ ] 36a. Push U's own alerts (undo PRs, fixes waiting for approval, escalations) through the notifier once
       U jobs run after Gate A. (U-012, U-018)
- [x] 37. Outside watcher: free uptime service checks `latest_status.json` is fresh. (U-016, P-001)
       Built: `dume/outside_watcher.py`; patrol pings Healthchecks.io (free) after saving results, only if
       `latest_status.json` is fresh. No ping in 5 h = email to Sir. Silent until the `DUME_HEARTBEAT_URL`
       secret exists. 165 tests pass.
- [x] 37a. Sir: Healthchecks.io account, one check (period 4 h, grace 1 h), ping link into the
       `DUME_HEARTBEAT_URL` secret. (P-001) Done 2026-12-13: check turned Up after a patrol.
- [x] 37b. Patrol no longer depends on GitHub's schedule (P-015). The watchdog starts the patrol when it is
       due (3.5 h old) and still alerts if it stalls (4.5 h). 169 tests pass.
- [ ] 37c. Sir: free cron-job.org job that starts the watchdog every hour (fine-grained token, only this
       repo, Actions read and write). (P-015)
- [ ] 38. Kill switch button on the dashboard (safe way to flip `paused`, decided then). (U-016)
- [ ] 39. Morning systems check line for Jarvis's brief. Needs Gate A and Sir's OK. (U-004)

## 4. Dell home server (Phase 2)
- [ ] 40. Sir: Ubuntu Server + Docker + Tailscale on the Dell. (U-001)
- [ ] 41. Move DUM-E and U jobs to the Dell, keep Actions as backup. (U-001)
- [ ] 42. Chat box on the dashboard to talk to DUM-E and U, private over Tailscale. (U-016)

## On hold
- U-017 Security checks go to EDITH (after DUM-E and U; EDITH can only watch, alert and press the kill switch).
- U-019 DUM-E that learns by itself (on hold: DUM-E stays AI-free; revisit after U is live).
