# KAS - project rules

The plan and its rules are in `PLAN.md` (KISS: no planning docs beyond it, no feature until the corpus needs it). Global WAS rules in `~/.claude/CLAUDE.md` apply.

*   **Plan status (plan-lite)**: Re-read PLAN.md before any major decision; whoever passes a step's Done when sets `done <date> <commit>` and the next step to `doing`.

*   **Document versions**: before editing any project doc, run the `doc-versions` skill (archive to `<folder>/revised/<name>-vNN.md`, version-free live name, `## Document versions` table last). Exempt: `data/sessions/`, code, logs. Never read `revised/` unless asked to restore.
*   **Session export**: on (`data/sessions/`). Never paste the Curseduca token or cookies into a session; transcripts are committed and pushed by `kas-sync.ps1`.
*   **Lanes**: `.claude/lanes.json`; start with `pwsh -File ~/.claude/was-lanes.ps1`. Briefs in `.planning/prompts/<code>-<Name>-brief.md` (from `~/.claude/templates/worker-brief.md`, must pass `brief-lint.js`), handoffs in `.planning/handoff/<code>-<Name>.md`.
*   **Supervised runs**: guards in `.claude/run-watch.json`. GTM code, files and models are off limits (read-only use of its venvs and Ollama on DCS4). DCS4's GPU is KAS's alone since 2026-11-30 (GTM assimilation complete): no idle-gate, heavy GPU jobs one at a time under `gpu.lock`.
*   **Long runs** (> ~10 min: fetch, transcribe, describe, embed): detached with `Start-Process`, log under the corpus folder.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v03 | 2026-11-30 14:53 | Claude (owner-Anny, on the user's word) | plan-lite: re-read PLAN.md before major decisions; whoever passes a Done when sets the step's Status |
| v02 | 2026-11-30 14:40 | Claude (owner-Anny, on the user's request) | Supervised runs: DCS4 GPU released to KAS (no GTM idle-gate), one job at a time under gpu.lock; GTM stays read-only |
| v01 | 2026-11-29 | Claude | Initial project rules: WAS tooling (doc versions, session export, lanes, run-watch) |
