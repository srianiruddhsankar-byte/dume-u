# DUM-E and U ideas (U-xxx)

Moved from the Jarvis repo (were I-153..I-161 there, then D-001..D-018). IDs are permanent; next free: U-021.
The blueprint's D-### references mean the matching U-### here.

- **U-001 · DUM-E and U: the feedback loop that keeps Jarvis evolving**: two helper bots behind Jarvis (Jarvis
  stays the boss and the only one Sir talks to). DUM-E is the inspector: runs diagnostics on Jarvis and the other
  AIs and logs every problem. U is the mechanic: fixes safe things at once and writes up bigger problems for Claude
  to fix in a thread. U never changes the live Jarvis code by itself. Brains: free models only, tiny or none for
  DUM-E. Likely home: the Dell (I-139). Sir rejected camera "Scan this" and overnight file jobs for them.
  (Sir, 2 Dec 2026)
  - Status: In progress (Phase 1, roadmap steps 1-18)
  - Related: U-002..U-009, I-139, I-115
- **U-002 · "Jarvis, run a diagnostic" / "status report"**: DUM-E checks reminders really fired, Calendar/Notion/
  Corelink/email connected, Groq limits, app build OK, and reports back through Jarvis. (Sir, 2 Dec 2026)
  - Status: In progress (steps 6-15 built; live checks after Gate A) · Related: U-001
- **U-003 · Mistake log becomes tests**: when Sir says "that's wrong, Jarvis", DUM-E saves it and the mistake
  becomes a test so it doesn't happen again. (Sir, 2 Dec 2026)
  - Status: In progress (step 22 built against the fake inbox; real inbox after Gate A) · Related: U-001, I-115
- **U-004 · Morning systems check**: one line in the morning brief: "All systems green, Sir" or "Email is down,
  U is on it". (Sir, 2 Dec 2026)
  - Status: Planned (step 39) · Related: U-001
- **U-005 · Speed watch**: DUM-E times every reply and flags when Jarvis is getting slow. (Sir, 2 Dec 2026)
  - Status: In progress (step 7 built; runs once step 13 is live) · Related: U-001
- **U-006 · Limit guard**: U spreads work across free models so Sir never hears "ask me in a minute".
  (Sir, 2 Dec 2026)
  - Status: In progress (steps 23, 25 built; wiring to real AIs open) · Related: U-001
- **U-007 · U's safe auto-fixes**: switch to a backup model, retry a failed reminder, restart the Dell helper.
  Anything bigger goes to Claude. (Sir, 2 Dec 2026)
  - Status: In progress (steps 19 and 24 built; actions wire up after Gate A) · Related: U-001
- **U-008 · DUM-E and U fix pipeline**: DUM-E is separate from Jarvis (so it still works if Jarvis breaks) and
  tests him through the live site like Sir does. Flow: DUM-E finds the mistake and where it is, U writes a fix
  on a separate branch (free coding model, e.g. Gemini), a second free AI reviews it (e.g. Qwen), DUM-E reruns all
  tests plus the failed check. A failure goes back to U, up to 3 tries, then it goes to Claude. Passing fixes open
  a PR that Sir checks and merges or bins. (Sir, 6 Dec 2026)
  - Status: Built against fakes (steps 27-29); goes live after step 20 and Gate A · Related: U-001, U-007, U-009
- **U-009 · Full log and end report**: everything DUM-E and U do is logged (a log file in the repo plus the PR
  history). Each fix PR ends with a plain report: what broke, where, what U changed, who reviewed it, test results,
  how many tries. Jarvis can read out a short version on "status report". (Sir, 6 Dec 2026)
  - Status: In progress (steps 2, 12, 21, 29 built; live after Gate A) · Related: U-008, U-002
- **U-010 · DUM-E watches every project**: the same checks cover Corelink and Sir's other projects, not just
  Jarvis. (Sir, 6 Dec 2026)
  - Status: In progress (step 10 built; runs once step 13 is live) · Related: U-001
- **U-011 · Weekly health score**: "Jarvis was 96% reliable this week, up from 91%", so improvement is visible.
  (Sir, 6 Dec 2026)
  - Status: Done (step 15; weekly score in `updates/weekly_health.json`) · Related: U-002, U-009
- **U-012 · Auto undo**: if a merged fix breaks something, DUM-E notices and U undoes it automatically.
  (Sir, 6 Dec 2026)
  - Status: Built against fakes (step 30); push alert ready (step 36), hooked up in step 36a · Related: U-008
- **U-013 · Watches the free AIs**: when a free model gets slower, worse or shuts down, U moves Jarvis to another
  before Sir notices. (Sir, 6 Dec 2026)
  - Status: In progress (step 26 built; needs real AIs) · Related: U-006
- **U-014 · Early warnings**: "Groq daily limit 80% used", "Deepgram key expires in a week". Shown as gauges on
  the DUM-E dashboard (U-016), plus an alert before anything runs out. (Sir, 6 Dec 2026)
  - Status: Done (steps 11, 34 and 36; dashboard gauges, alerts and push alerts; live usage
    numbers wait on P-014) · Related: U-006, U-013
- **U-015 · Four changelogs**: Jarvis, DUM-E, U, and one for the fixes DUM-E and U made. Plain English, written
  weekly. Part of the full log (U-009). (Sir, 6 Dec 2026)
  - Status: Built (step 32; scheduled once U goes live) · Related: U-009
- **U-016 · Their own home, separate from Jarvis**: a private website (dashboard with status, gauges, reports,
  changelogs and a chat box to talk to DUM-E and U) plus alerts through free Web Push to the installed dashboard app (Sir chose this over ntfy).
  Never through Jarvis, so they still work and can warn Sir if Jarvis breaks or is taken over. (Sir, 6 Dec 2026)
  - Status: In progress (dashboard, push alerts and outside watcher built in steps 33-37; steps 38, 42 next) · Related: U-001, U-009
- **U-017 · Security checks go to EDITH**: a separate guard (I-137) so nobody checks their own work. EDITH watches
  Jarvis, DUM-E and U for leaked keys, odd logins, strange actions and risky code in fixes, and reports on the
  same dashboard. (Sir, 6 Dec 2026)
  - Status: On hold (Sir, 6 Dec: EDITH comes after DUM-E and U, and needs more jobs than security) · Related: I-137, U-016
- **U-018 · Proactive suggestions**: DUM-E and U don't only fix what breaks. They suggest improvements and updates
  before anything goes wrong (a faster free model, a slow tool, a repeated ask that could become a shortcut).
  (Sir, 6 Dec 2026)
  - Status: In progress (step 31 built; push alerts in step 36; U's own alerts in step 36a) · Related: U-001, U-014
- **U-019 · DUM-E that learns by itself**: could DUM-E be machine learning and improve on its own? For now no:
  the safety rules keep DUM-E AI-free so it stays a fixed, trustworthy referee. Learning happens through
  mistake tests (U-003), U's suggestions (U-018) and the weekly score. Revisit after U is live. (Sir, 8 Dec 2026)
  - Status: On hold (conflicts with the no-AI-in-DUM-E rule) · Related: U-003, U-018
- **U-020 · Connect U to the free AIs**: one small client for Gemini, Groq and OpenRouter (Qwen), keys only from
  GitHub Secrets by name, plugged into the code surgeon as coder and reviewer, moving to a backup model if one
  fails. (Sir, 10 Dec 2026: build the next step while the keys are set up)
  - Status: Done (step 32a; goes live once the keys, real model names (P-008) and Gate A are in place) · Related: U-006, U-008
