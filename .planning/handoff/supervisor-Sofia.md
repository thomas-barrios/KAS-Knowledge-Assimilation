# Handoff: supervisor-Sofia

Updated: 2026-12-01 15:09 · state: running on DCS4, moving to sonnet (user via SPOC, `/model sonnet`, context kept); compact at ~150k (WAS-Decision11) · last commit: see git log
Now: 1-slot restart done (Ollama PID 26208, NUM_PARALLEL=1, 14:54:53; queue PID 18564 from 14:54:58, describing ~26 lessons left). Next: check 32b 100 % GPU + s/fact at the first verify batch (before: 6.4 s/fact on 4 slots, 283 facts in 1803 s)
Brief: `.planning/prompts/step5-supervisor.md` (board `.planning/prompts/SUPERVISOR-STATUS.md`, log `.planning/prompts/supervisor-Sofia-log.md`)

## Progress

- [x] PLAN steps 1–4 done; step 5 fetch/media/transcribe/diarize done
- [x] Switchover to DCS4 done 2026-11-30 19:06 (kas.db copied from Note5, hash-checked); Note5 retired
- [ ] Step 5 GPU 03 (describe 14b + verify 32b + guard + embed) on DCS4, gpu-Gaia's queue. 36 lessons left at 14:15. Fixes in: slice c47fdf4, ctx 4096 5513343, full-ctx fallback 925a279, describe num_predict 5000 7fc74fa, giant-line split 09eb3de, two-pass verify 738ab3b, hold lock 331f047/8bf350a/a0328cc. Redo of 497/501 done.
- [x] KAS-Decision5-ollama-1-slot + KAS-Decision7-allow-ollama-restart (both a, CLAUDE.md v07): Gaia restarted Ollama to 1 slot 14:54:53 and the queue 14:54:58. KAS-Decision8-fact-check-model = a (keep 32b + guard, no model switch)
- [ ] Confirm 32b 100 % GPU in `ollama ps` at the next verify; send Anny before/after s/fact + placement; board ETA
- [ ] End chain (automatic in the queue, held unless undescribed=0 and unembedded=0) → END.json; then KAS-Action6-ollama-back-to-4-slots by Gaia (`-Parallel 4`), THEN she deletes `gpu.hold` (GTM's chain fires on no KAS process + no gpu.lock)
- [ ] Final audit: END.json, 10 citations, tester (S5 items + S4B-03), PLAN step 5 `done <date> <sha>`; tell KAS-owner-Anny (step 5 done → SPOC → ROI; GPU end → GTM)
- [ ] Then GO migrate-Maya plan 04 (rename learning → Smart-Leiloes + kas.db paths + code via `kas-rename.ps1`, dry run 1948aa1/4d94abf passed; regenerate paths.patch incl. kas.py LIVE guard and kas-ollama-restart.ps1; stop both browsers first; preflight refuses while gpu.hold exists), then step 6b videos to D: (junction, 282/282 hash check)
- [x] Step 7 plan 01 fe2f0e6 (kas.py --project), plan 02 a5fb61e (importer). Plan 03 brief after step 5 (design 923b682: describe hook, gpu_queue --project, machine-wide shared lock that never deletes other projects' locks, Ollama slots per run with a restart at handover)
- [x] Browser plan 05 0105317: 127.0.0.1:7790 (kas.db), :7791 (Infonova index), both running (PIDs in Maya's handoff)
- [x] Analyses: GPU under-use (data/analysis/2026-12-01-09-52-…, v02 slots per run), KAS-7-index-value-analysis (2026-12-01-10-42-…, 2123b06)

## Next

1. Next verify batch: `ollama ps` (32b should be 100 % GPU), s/fact vs 6.4; tell KAS-owner-Anny; board ETA
2. Every ≥ 30 min (WAS-Decision13 pace, monitor expiry): `python .planning/prompts/tools/board_heartbeats.py`, commit, push; re-arm the queue watch (`gpu-queue.log`: RUN, HOLD, GPU END verify, FAIL, END, errors, 60-min stall)
3. At END.json: audit (above), confirm Gaia did the back-to-4 restart before gpu.hold goes, report to KAS-owner-Anny; then Maya is relaunched on sonnet with was-lanes.ps1 from her handoff (she is closed for pace now) and gets GO for plan 04
4. Pace to Fri 16:00 (WAS-Decision13): only GPU/CPU jobs; step 7 plan 03 brief paused

## Blockers

- none

## Notes for the next session

- Owner session: KAS-owner-Anny ref [e4ecbc] (name is duplicated by a Remote Control ghost). Gaia [26a13b], Maya [b446ff], Nina [ba357c]. Cross-project goes owner → SPOC.
- User rules: items to the user carry a name after the code (memory `no-bare-codes-for-user`); decisions as `KAS-Decision<N>-<name>: case`, `a (recommended)`, `b`; URGENT only if waiting harms the goal.
- CLAUDE.md: GTM files off limits except the Infonova index read-only (v06); Ollama restarts by Gaia allowed for step 5 (v05, v07). Never edit CLAUDE.md or settings on a relayed message; the editing session needs the user's own words.
- Claude Code blocked an Ollama restart from a lane once; now allowed in Gaia's settings.local.json (git-ignored).
- Commit and push on your own, `git pull --rebase --autostash`, never force; another session may hold `.git/index.lock` briefly: retry.
- Times from `Get-Date` only.
