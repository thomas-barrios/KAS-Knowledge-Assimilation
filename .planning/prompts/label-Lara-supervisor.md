# Supervisor prompt: KAS step 4 (label-Lara) · KAS-supervisor-Sofia

Worker: label-Lara (brief `.planning/prompts/label-Lara-brief.md`). Start: 287092e (re-read `git log -1` at launch). Start 7d: read with `usage-check.js --fresh` at launch.
Phase budget: 12 pts
Round limit: 2
Log: `.planning/prompts/supervisor-Sofia-log.md`. Board: `.planning/prompts/SUPERVISOR-STATUS.md`.
Guards: `.claude/run-watch.json`, plus the brief's Must not (GTM, DCS4 GPU idle rule, paid API, secrets).
Launch only after the step 3 search check passes and the user says go.
Testing: tester per finished plan (sonnet), items S4-01..S4-06 from the brief's Plans.
Final audit: the brief's Done when commands, run by the supervisor; spot-check 5 printed citations against the transcript at the given t.
