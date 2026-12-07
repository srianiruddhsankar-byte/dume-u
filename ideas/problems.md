# Problems (P-xxx)

Known problems to solve, from the blueprint. Next free: P-006.

- **P-001 · Scheduled runs can be late or stop**: GitHub cron runs can be delayed, and a stalled DUM-E
  would go unnoticed. Fix: watchdog with a 4.5 h grace, plus an outside uptime watcher.
  - Status: Open · Roadmap: steps 14, 37
- **P-002 · GitHub turns off schedules after 60 days without activity**: Fix: DUM-E's regular sanitized
  commits keep the repo active; the watchdog alerts if schedules stop.
  - Status: Open · Roadmap: step 14
- **P-003 · Gemini doesn't report usage**: its gauge must be estimated from DUM-E's own request count.
  - Status: Open · Roadmap: step 11
- **P-004 · Jarvis has no test routes yet**: today it only has `/chat`. Stage 0 in the Jarvis repo adds
  the test key, test tag, cleanup and mistake inbox. Only after Sir says connect.
  - Status: Open · Roadmap: step 17
- **P-005 · iPad push needs a Home Screen install**: Web Push on iPad only works after the dashboard is
  added to the Home Screen once.
  - Status: Open · Roadmap: step 35
