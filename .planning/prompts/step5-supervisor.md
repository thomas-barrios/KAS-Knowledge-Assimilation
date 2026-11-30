# Supervisor prompt: KAS step 5 parallel lanes (gpu-Gaia, media-Mila, check-Cora) + step 4 (label-Lara) · KAS-supervisor-Sofia

Workers: gpu-Gaia, media-Mila, check-Cora, verify-Vera (added 13:40, user chose S4-01 option B), store-Dana (added 13:50, user: videos to DCS4, delete Note5 copies), migrate-Maya (added 11-30 17:10, user: DCS4 as production, "prep now") (briefs `.planning/prompts/<lane>-brief.md`) and label-Lara (`label-Lara-supervisor.md`). Start: 05febe5. Start 7d: 34 %.
Phase budget: 24 pts (gpu 10 + media 3 + check 2 (was 4; done at 1) + verify 5 + store 4; migrate 3 from the unspent store/check/verify points), plus label-Lara's own 12 pts
Round limit: 2
Log: `.planning/prompts/supervisor-Sofia-log.md`. Board: `.planning/prompts/SUPERVISOR-STATUS.md` (keep the Timeline table current).
Guards: `.claude/run-watch.json`, plus each brief's Must not. GPU: one job at a time through `C:\KAS-Corpus\learning\gpu.lock`. Since 2026-11-30 14:35 the DCS4 GPU is KAS-only (user: GTM is done), so there's no idle gate. Fetch: 1–2 requests (the detached PID 17244, untouched). GTM off limits.
Hard stops (user's standing instruction, user AFK): phase budget, C: below 40 GB free, 401/403 on the fetch (GTM's GPU stop was dropped 2026-11-30: GPU is KAS-only).
Why 4 workers, not 8: one `kas.db`, one `manifest.jsonl` writer, one GPU and one laptop CPU. Per-slug lanes would only queue behind the same GPU and fight over the same files.
Testing: tester per finished plan (sonnet), items from each brief's Plans.
Final audit: `python kas/check_corpus.py counts --strict` exits 0, and `check_corpus.py cite --n 10` gets reviewed: the PLAN step 5 done-when.
