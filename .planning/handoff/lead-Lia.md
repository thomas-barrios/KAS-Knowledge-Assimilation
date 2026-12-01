# Handoff: lead-Lia

Updated: 2026-12-01 16:10 · brief: `.planning/prompts/lead-Lia-brief.md` · start from this file and the status board.

## State (17:10)
- GPU released 16:30 by the lead (KAS-Decision9 a): END.json written 16:27 (ok=false only because counts --strict exit 1), Ollama 4 slots, up (0.40.18), gpu.hold and gpu.lock gone. GTM may start.
- counts --strict: short=3, slug outros-conteudos-mentoria-dza-1746633599692 has video 22 but registered/described/embedded 21. cite 10/10 valid, query check 10/10, unverified 0.
- All old KAS sessions offline. No SPOC: report to the user.

## Next
0. 17:25 step 6b copy RUNNING detached: robocopy C:..\mediaideos -> D:\KAS-Corpus\Smart-Leiloes\mediaideos, log C:\KAS-Corpus\Smart-Leiloesobocopy-6b.log. When it exits (0 failed): SHA-256 D: files vs sha_dcs4 in store-verify.csv (282/282), rename C: videos to videos.old, junction C: -> D:, Test-Path 282/282 on kas.db paths, only then delete videos.old, check ports 7790/7791 and counts --strict 282/282. Then PLAN row 6b done (doc-versions first).
1. Steps 5, 6 DONE (6: 51f3c52, corpus = C:\KAS-Corpus\Smart-Leiloes). Step 6b videos C: -> D: per PLAN row 6b (worker subagent, detached robocopy, hash check).
2. Flaky full-pytest hang in test_gpu_queue end-chain test (1 in 3).
3. Step 7 plan 03 paused until Fri 04/12 16:00 (gpu-Gaia.md After step 5).
4. Delete kas.db.pre-rename only when the user agrees.

## Rules
- Over pace: GPU/CPU jobs only until Fri 04/12 16:00 (WAS-Decision13), one subagent at a time.
