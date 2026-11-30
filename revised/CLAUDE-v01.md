# KAS - project rules

The plan and its rules are in `PLAN.md` (KISS: no planning docs beyond it, no feature until the corpus needs it). Global WAS rules in `~/.claude/CLAUDE.md` apply.

*   **Document versions**: before editing any project doc, run the `doc-versions` skill (archive to `<folder>/revised/<name>-vNN.md`, version-free live name, `## Document versions` table last). Exempt: `data/sessions/`, code, logs. Never read `revised/` unless asked to restore.
*   **Session export**: on (`data/sessions/`). Never paste the Curseduca token or cookies into a session; transcripts are committed and pushed by `kas-sync.ps1`.
*   **Lanes**: `.claude/lanes.json`; start with `pwsh -File ~/.claude/was-lanes.ps1`. Briefs in `.planning/prompts/<code>-<Name>-brief.md` (from `~/.claude/templates/worker-brief.md`, must pass `brief-lint.js`), handoffs in `.planning/handoff/<code>-<Name>.md`.
*   **Supervised runs**: guards in `.claude/run-watch.json`. GTM code and runs are off limits; heavy GPU jobs only when GTM's GPU is idle, one at a time.
*   **Long runs** (> ~10 min: fetch, transcribe, describe, embed): detached with `Start-Process`, log under the corpus folder.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v01 | 2026-11-29 | Claude | Initial project rules: WAS tooling (doc versions, session export, lanes, run-watch) |
