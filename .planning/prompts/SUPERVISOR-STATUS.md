# Run status: KAS step 5 · updated 2026-12-01 14:54 · supervisor KAS-supervisor-Sofia
State: running (on DCS4; Note5 retired from the run)
Last: PROGRESS 14:15 · 36 lessons left (56 at 13:46; course lessons ~2 min each, bonus lessons 6–16 min) → GPU free ~16:00–20:00, step 5 done ~1 h after · queue on 4 slots, lock hold working at each batch boundary · KAS-Decision5-ollama-1-slot: offered again only if the user is present at a boundary
Budget: step 5: 14 of 24 pts (7d 34 → 48 %)

| Lane | State | Plan / step | Last commit | Heartbeat | Handoff | Gate | Blocker → who, next step |
| --- | --- | --- | --- | --- | --- | --- | --- |
| gpu-Gaia | running | 03 GPU on DCS4 (queue PID 17852 since 22:48, 925a279), then 04 end chain (auto) | 925a279 22:40 | 14:53 | [h](../handoff/gpu-Gaia.md) | pytest 60/60 · 21/21 verdicts equal | — |
| migrate-Maya | idle (done, next: step 6 rename) | 03 switchover done | 96c704c 19:06 | 19:06 | [h](../handoff/migrate-Maya.md) | DCS4 check 4/5 + accepted wal/shm exception | — |
| monitor-Nina | running | usage watch every 15 min (last tick ok, 5h 7 %, 7d 53 %; next 21:55) | 9f19795 19:52 | 14:19 | [h](../handoff/monitor-Nina.md) | — | — |
| owner-Anny | running (KAS-owner-Anny, ex was-wolf-ai-setup-b6, since 23:28) | user's window; dashboard cron :07/:37 | — | 14:20 | [h](../handoff/owner-Anny.md) | — | — |
| Vera, Cora, Dana, Lara, Mila, Clara | done | — | — | — | — | tester passes in the log | wake only for the final audit if needed |

## Timeline (for the Gantt)

| Task | Lane | Start | End | State |
| --- | --- | --- | --- | --- |
| Step 1 copy GTM tools | cc-Clara | 11-28 | 11-29 morning | done 5a27085 |
| Step 2 fetch Module 01 | cc-Clara | 11-29 morning | 11-29 09:20 | done 42fbeb2 |
| Step 2/5 full-course fetch | fetch PID 17244 | 11-29 09:24 | 11-29 12:37 | done, counts match |
| Step 3 transcribe Module 01 + search check | cc-Clara, Sofia | 11-29 09:46 | 11-29 10:45 | done 264cce8 |
| Step 4 describe 362/371 + embed + query | Lara | 11-29 11:08 | 11-29 11:57 | done |
| Step 4 fact check (B, then a: 32b + negation guard) | Vera | 11-29 14:11 | 11-30 13:41 | done 9cc79ff |
| Step 5 media for all slugs | Mila + Dana | 11-29 11:30 | 11-30 07:51 | done 282/282 |
| Videos → DCS4 copy + verify | Dana | 11-29 14:11 | 11-30 00:10 | done 282/282 |
| Cutover (deletes + symlink) | Dana | — | — | cancelled (videos kept) |
| Step 5 GPU 01 transcribe | Gaia | 11-29 12:00 | 11-30 15:16 | done 282/282 |
| Step 5 GPU 02 diarize immersions | Gaia | 11-29 14:06 | 11-30 15:50 | done |
| Step 5 GPU 03 on Note5 (describe 14b + 32b check + guard + embed) | Gaia | 11-30 15:50 | 11-30 18:08 (stopped by user) | 28 described, kas.db copied to DCS4 |
| Step 5 GPU 03 on DCS4 (rest: 242 lessons) + end chain | Gaia | 11-30 19:07 | est. 12-01 ~12:00–13:00 (~20 lessons per hour) | running PID 17852 |
| Step 5 check_corpus.py counts + cite | Cora | 11-29 11:29 | 11-29 11:40 | done |
| End chain (verify --all, guard-only --all, re-embed, counts --strict, cite, query --check → END.json) | Gaia queue (auto) | after GPU 03 | +~30 min | queued |
| Step 5 final audit (counts --strict, 10 citations, S4B-03 query rerun) | Sofia + Tania | after END.json | est. 12-01 13:00–14:00 | queued |
| DCS4 prep (code, venv, corpus copy) | Maya | 11-30 16:41 | 11-30 17:03 | done 0ee4407 (counts 7/7) |
| SECRETS path per host | Maya plan 02 | 11-30 17:04 | 11-30 17:05 | done 52c9179 |
| DCS4 switchover (kas.db copy + check) | WAS + Maya plan 03 | 11-30 19:03 | 11-30 19:06 | done 96c704c (hash = Note5, integrity ok, pytest 57, counts 7/7) |
| Usage watch | Nina | 11-29 11:17 | until stopped | running (resumed 19:12) |

## Needs the user

- [KAS-Action6-ollama-back-to-4-slots]: nothing for the user since 14:20 (KAS-Decision7-allow-ollama-restart: a, CLAUDE.md v07): gpu-Gaia runs `kas-ollama-restart.ps1 -Parallel 4` herself when step 5's GPU work ends (END.json), then deletes gpu.hold so GTM's run starts

- Decided 14:5x (user via SPOC, KAS-Decision8-fact-check-model: a): keep qwen3:32b + guard, no model switch; 100 % GPU comes from the 1-slot restart (the 32b is already the ~20 GB quant, 25 GB only because of 4 KV slots).
- Decided 14:20 (user, direct in Gaia's session, KAS-Decision7-allow-ollama-restart: a): Gaia restarts Ollama to 1 slot at the next batch boundary and back to 4 before releasing the GPU.

- Decided 10:4x (user, KAS-Decision5-ollama-1-slot: a): Ollama 1 slot for the rest of step 5; the queue stops at a batch boundary, you run the restart with -Parallel 1 (lines sent when due); gpu.hold keeps the GPU for KAS until 4 slots are back.

- Decided 23:58 (user, direct, KAS-D3-ollama-1-slot-tonight): "(b) Restart now": Ollama restarted once with 1 slot so the 32b check runs fully on the GPU (CLAUDE.md v05, a1d28e3); gpu-Gaia does it at a batch boundary.

- Decided (user, KAS-D2-rename-folder): rename C:\KAS-Corpus\learning → C:\KAS-Corpus\Smart-Leiloes right after the step 5 audit (default timing): migrate-Maya plan 04, ~30 min, no GPU pause; est. 12-01 afternoon.
- Decided 21:34 (user (a) + 'generalize so any project assimilates and manages its own corpus'): PLAN v05 step 7 'Corpus per project (self-serve)' (0f7f2a2), Done when in numbers there. 3 plans: 01 entry kas.py --project + per-project config, Smart-Leiloes unchanged; 02 import adapters (files, e-mail) + incremental; 03 how-to + a GTM session builds a test corpus. Starts after step 6; est. done 12-02 evening.
- FYI: ROI holds its run 02 until KAS finishes Smart Leilões (step 5 done); owner-Anny tells ROI-owner-Anny then.

- Closed 19:47 [KAS-A1-note5-cleanup]: on Note5, the stale gpu.lock, gpu-queue.STOP and C:\KAS-Corpus\KAS-final (a copy of the DCS4 kas.db, same sha) removed by the supervisor on the user's "do it"; Note5's own kas.db kept.
- Decided 19:17: fact check stays 32b + guard.
- Closed 19:18: C:\KAS on DCS4 removed by the user. Closed ~19:25: C:\KAS-Corpus\code removed by the user (decision #9).
- Closed: CLAUDE.md v04 (34c02c0, user's direct word) records the GPU rule.
- Decided 19:46 (user, in force): DCS4's 4090 is shared with GTM; KAS GPU 03 goes first; KAS announces GPU start/end to KAS-owner-Anny. Announced start 19:07.
- FYI: C:\KAS-Corpus\learning\_note5-final (18:14 pre-checkpoint kas.db + wal) is superseded by the 19:04 checkpointed copy in use; kept as a backup, not placed.
- Closed 19:06: DCS4 is the KAS home; switchover done (kas.db copied by WAS, Maya check 96c704c).
- FYI: Note5's last verify (28 lessons, 17:31) was cut by the stop; DCS4's first verify re-checks them (30 lessons), so batch 1 runs longer.
- FYI: DCS4 check found a 0-byte kas.db-wal + shm from a read at 19:04; the hash still equals Note5's, accepted.
- Decisions in force: fact check a + 32b · keep videos · DCS4 GPU shared with GTM, KAS GPU 03 first (CLAUDE.md v04) · plan-lite status (CLAUDE.md v03).
