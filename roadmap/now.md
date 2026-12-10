# Now

Phase 1: DUM-E checks on GitHub Actions + reports. Highest priority first.
Each step is one small PR (under ~300 lines). "Sir:" steps are done by Sir with help in chat.
DUM-E is built and tested against a fake Jarvis only, until Gate A.
Audit 2026-12-08: steps 4 and 6-11 were built in Antigravity (code + 17 passing tests, fake responses only).

## A. Safety first
- [x] 1. Repo skeleton: folders from the blueprint, `requirements.txt` (httpx, pytest), `config.yaml`
      (thresholds, targets, `paused` flag), `.gitignore` for secrets, CI that runs pytest. (U-001)
      Built: folders, `requirements.txt` (+ pyyaml), `config.yaml` with `paused: false`, `.gitignore`,
      `.github/workflows/ci.yml` (tests + secret scan; runs once pushed).
- [x] 2. Leak guard: free secret scan in CI on every PR, plus a `sanitize()` helper (no names, no raw
      bodies or tracebacks) with tests. Everything written to the repo goes through it. (U-009)
      Partly done: shared `dume/sanitize.py` (`sanitize()`, names from `DUME_PRIVATE_NAMES` become "Sir")
      with tests, `.gitleaks.toml`, gitleaks job in `ci.yml`.
- [x] 3. Sir: protect `main` (PRs only, CI must pass) and add GitHub Secrets by name
      (`JARVIS_API_URL`, `DUME_TEST_API_KEY`). No values in Git, ever. (U-001)
      Done 2026-12-09: ruleset `protect main` is active (PR required, `tests` + `secret-scan` must pass,
      no force push, no delete). The secret names are added at Gate A (step 16), not before.
- [x] 4. `dume/self_health.py`: checks secrets exist, `config.yaml` parses, outbound HTTPS works. (U-001)
- [x] 5. Fake Jarvis for tests: a small mock of the Stage 0 test routes, so DUM-E is fully tested
      without touching the real Jarvis. (U-001)
      Built: `dume/tests/fake_jarvis.py` (refuses requests without the test header) + tests.

## B. DUM-E checks (no AI)
- [x] 6. Inspector core: check runner + 2-strike blip filter (retry once after 15 s). (U-001, U-002)
- [x] 7. Reachability and speed check: `GET /health` timed against the latency threshold. (U-005)
- [x] 8. Pre-run `[DUME-TEST]` sweep + reminder, calendar and notes checks (create, verify, delete). (U-002)
- [x] 9. Quick Q&A check through `/chat`. (U-002)
- [x] 10. Android build check (latest `main` run on the app repo) and a target list in `config.yaml`
       so the same checks can cover Corelink and other projects. (U-002, U-010)
- [x] 11. Limits and keys: `bridge/key_metadata.json` (dates only), Groq usage from headers, Gemini
       usage estimated from DUM-E's own count, warn at 80%. (U-014, P-003)

## C. Reports and schedule
- [x] 12. `bridge/status_publisher.py`: sanitized `latest_status.json` + `logs/dume_runs.jsonl`
       + a plain run report in `reports/dume/`. (U-002, U-009)
       Built: GREEN / AMBER / RED status, IST times, morning line, all sanitized; 29 tests pass.
- [x] 13. `dume_patrol.yml`: IST cron on off-minutes, concurrency lock, commits sanitized results.
       Runs against the fake Jarvis until Gate A. (U-001)
       Built: `dume/run_patrol.py` + `dume_patrol.yml` (every 4 h at :17 IST; results go to a `status` branch
       so `main` stays PR-only; RED fails the run so GitHub emails Sir). `jarvis_mode: fake` in config.
- [x] 14. `dume_watchdog.yml`: alert if the last run is older than 4.5 h; crash alert on patrol
       failure (GitHub's failure email, plus Web Push alerts since step 36); keep-alive commits. (P-001, P-002)
       Built: `dume/watchdog.py` + hourly `dume_watchdog.yml`; it also re-enables both schedules (P-002).
       Patrol now also runs the limits check, and the Android build check in live mode (P-012).
- [x] 15. Weekly digest: weekly health score in `updates/weekly_health.json` + 30-day pruning of
       `reports/` and `logs/`. (U-011, U-009)
       Built: `dume/weekly_digest.py`, runs at the end of every patrol (score from the run log, 30-day pruning).

## D. Gate A: connect to Jarvis (only when Sir says so)
- [ ] 16. GATE: Sir says "connect DUM-E to Jarvis". Nothing below starts before this.
- [ ] 17. Stage 0 in the Jarvis repo (its own thread): limited test key, `X-Dume-Test-Run` tag,
       `DELETE /test-cleanup`, mistake inbox routes, model allowlist. Jarvis never calls dume-u. (P-004)
- [ ] 18. Point DUM-E at the live Jarvis, map real routes in `config.yaml`, watch one week. (U-001, U-002)
