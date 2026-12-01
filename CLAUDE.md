# KAS - project rules

The plan and its rules are in `PLAN.md` (KISS: no planning docs beyond it, no feature until the corpus needs it). Global WAS rules in `~/.claude/CLAUDE.md` apply.

*   **Plan status (plan-lite)**: Re-read PLAN.md before any major decision; whoever passes a step's Done when sets `done <date> <commit>` and the next step to `doing`.

*   **Document versions**: before editing any project doc, run the `doc-versions` skill (archive to `<folder>/revised/<name>-vNN.md`, version-free live name, `## Document versions` table last). Exempt: `data/sessions/`, code, logs. Never read `revised/` unless asked to restore.
*   **Session export**: on (`data/sessions/`). Never paste the Curseduca token or cookies into a session; transcripts are committed and pushed by `kas-sync.ps1`.
*   **Lanes**: `.claude/lanes.json`; start with `pwsh -File ~/.claude/was-lanes.ps1`. Briefs in `.planning/prompts/<code>-<Name>-brief.md` (from `~/.claude/templates/worker-brief.md`, must pass `brief-lint.js`), handoffs in `.planning/handoff/<code>-<Name>.md`.
*   **Supervised runs**: guards in `.claude/run-watch.json`. GTM code, files and models are off limits (read-only use of its venvs and Ollama on DCS4). Exception (user, 2026-12-01, in KAS-owner-Anny's session: "KAS may open and test C:\KAS-Corpus\Infonova\_index read-only"): KAS, as the tooling owner, may open and test `C:\KAS-Corpus\Infonova\_index` read-only (SQLite `mode=ro`, never `immutable=1`; short queries, connection closed per request, so GTM's WAL checkpoints are never pinned); it never writes there. One exception (user, 2026-11-30 23:58, in KAS-supervisor-Sofia's session: "(b) Restart now"): gpu-Gaia may restart DCS4's `ollama serve` once with `OLLAMA_NUM_PARALLEL=1` (all other settings unchanged), at a batch boundary. Exception (user, 2026-12-01 14:20, in KAS-gpu-Gaia's session: "Add the "permissions.allow" entries from D:\Projects\KAS-Knowledge-Assimilation\.planning\prompts\KAS-allow-list-proposal.json to D:\Projects\KAS-Knowledge-Assimilation\.claude\settings.local.json. This is my direct approval of KAS-Decision7-allow-ollama-restart (a) and WAS-Decision8-allow-lists (a); then run the 1-slot restart at the next batch boundary yourself and go back to 4 slots before releasing the GPU."): for step 5, gpu-Gaia may restart DCS4's `ollama serve` with `kas-ollama-restart.ps1` to 1 slot (`-Parallel 1`) at a batch boundary and back to 4 slots (`-Parallel 4`) before releasing the GPU (then `gpu.hold` is deleted); nothing else in Ollama changes. DCS4's 4090 is shared with GTM since 2026-11-30 20:55 (user): KAS GPU 03 (step 5) goes first; KAS announces GPU start and end through KAS-owner-Anny to GTM's owner, and GTM loads no models on DCS4 in between. Heavy GPU jobs one at a time under `gpu.lock`.
*   **Long runs** (> ~10 min: fetch, transcribe, describe, embed): detached with `Start-Process`, log under the corpus folder.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v07 | 2026-12-01 14:20 | Claude (KAS-gpu-Gaia, on the user's direct word in this session) | Supervised runs: gpu-Gaia may restart DCS4 ollama serve to 1 slot and back to 4 for step 5 (kas-ollama-restart.ps1) |
| v06 | 2026-12-01 00:19 | Claude (KAS-owner-Anny, on the user's direct word) | Supervised runs: KAS may open and test C:\KAS-Corpus\Infonova\_index read-only (mode=ro, short queries) |
| v05 | 2026-11-30 23:59 | Claude (KAS-supervisor-Sofia, on the user's direct word "(b) Restart now") | Supervised runs: one-time exception to read-only Ollama: restart DCS4 ollama serve with OLLAMA_NUM_PARALLEL=1 |
| v04 | 2026-11-30 20:55 | Claude (owner-Anny, on the user's word "y") | Supervised runs: DCS4 GPU shared with GTM, KAS GPU 03 first, start/end announced owner to owner |
| v03 | 2026-11-30 14:53 | Claude (owner-Anny, on the user's word) | plan-lite: re-read PLAN.md before major decisions; whoever passes a Done when sets the step's Status |
| v02 | 2026-11-30 14:40 | Claude (owner-Anny, on the user's request) | Supervised runs: DCS4 GPU released to KAS (no GTM idle-gate), one job at a time under gpu.lock; GTM stays read-only |
| v01 | 2026-11-29 | Claude | Initial project rules: WAS tooling (doc versions, session export, lanes, run-watch) |
