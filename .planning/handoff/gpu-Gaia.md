# Handoff: gpu-Gaia

Updated: 2026-12-01 02:23 · state: RUNNING, queue PID 29540, undescribed=126; immersions are long (60-73 facts), ~5 min/lesson; 3 describe JSON truncation fails (num_predict 2500 in describe_course, reported) · last commit: 1ab06d9
Now: labeling long immersion lessons (queue PID 13772 since 05:23, two-pass verify 738ab3b; redo 497/501 done 05:55), ~116 left
Brief: `.planning/prompts/gpu-Gaia-brief.md`

## Progress

- [x] 01 S5-G1 gpu_queue.py lock + loop (c910426 … e1bb051); S5-G2 transcribe 282/282 (supervisor board)
- [x] 02 S5-G3 diarize done ([SPEAKER_nn] tags in lesson.md)
- [ ] 03 describe + verify (32b) + embed: was running on Note5 (PID 25152, ~70 of 282 described at 17:15). Its results live only in Note5's kas.db; DCS4 has no kas.db (migrate copied with /XF kas.db*)
- [x] 04 S5-G7 end chain in gpu_queue.py (9491ec7): verify all described (32b) -> guard-only --all -> re-embed guard changes -> counts --strict -> cite --n 10 -> query "desocupação" --k 10 --check -> `C:\KAS-Corpus\learning\END.json` + `gpu-end-<step>.log`. Runs on its own when describe/embed drain (unless `--no-end`); `--end` runs it alone under the lock
- [-] 04 S5-G6 Note5 bridge: CANCELLED by the supervisor at ~17:50 (user: Note5 no longer active, everything runs from DCS4). The script was never committed

## Next

1. Wait for the supervisor's GO. It depends on whether the user gets Note5's kas.db over (copy kas.db plus -wal/-shm, or use sqlite .backup, after the Note5 queue stops)
2. On GO, on DCS4 (pwsh): pre-flight must print True: `$L='C:\KAS-Corpus\learning'; $n5=@(Get-NetTCPConnection -LocalPort 22 -RemoteAddress 192.168.1.68 -State Established -EA SilentlyContinue).Count; ($n5 -eq 0) -and -not (Test-Path "$L\gpu.lock") -and -not (Test-Path "$L\gpu-queue.STOP") -and (Test-Path "$L\kas.db")`. Then `Start-Process 'D:\Projects\KAS-Knowledge-Assimilation\.venv\Scripts\python.exe' -ArgumentList 'kas/gpu_queue.py','--run','--idle-exit','240' -WorkingDirectory 'D:\Projects\KAS-Knowledge-Assimilation' -RedirectStandardOutput "$L\gpu-queue.out.log" -RedirectStandardError "$L\gpu-queue.err.log" -WindowStyle Hidden -PassThru`. No `--redo` (log: 15:50:12 REDO item:19 exit 0). ETA = undescribed × ~4 min + end chain ~15 min. Report the first batch rate to the supervisor
3. If there's no kas.db: rebuild with register.main() (CPU) then the full queue, about 12–19 h of GPU for 282 lessons. Item ids won't match Note5's and 362/371 need a new S4B test (told the supervisor)
- Step 7 plan 01 (brief .planning/prompts/gpu-Gaia-step7-brief.md): DONE 00:40. kas/kas.py --project <P> init|status|assimilate|describe|embed|query|browse (subprocess, env KAS_CORPUS/KAS_DB/INDEX_DB per project), tests/test_kas_cli.py 5 passed, full pytest 68, docs/USING-KAS.md v02 'Start a corpus'. Next: plans 02-03 (import, media, GPU path) on supervisor GO
- Step 7 plan 02 DESIGN (note only, no code until the brief):
  - New `kas/importer.py`, called as `kas.py --project P import <src> [--kind files|mail]`; kas.py gets an `import` entry (one line in COMMANDS)
  - Files: walk <src> (read-only), skip noise by ext (exe/dll/iso/zip...; same list as repo.NOISE_EXT), SHA-256 each file, copy once to `P/repo/<sha[:2]>/<sha>.<ext>` (content-addressed, so a re-copy is a no-op), register via `assimilate.register_files(con, "files:<label>", ...)` with local_path = repo copy, `items.sha256`, `dup_of` = first item with the same sha. Text: .txt/.md/.csv/.json/.html as-is; .docx/.xlsx/.pptx via zipfile + xml (stdlib); .pdf needs a reader (pypdf is not stdlib: decide: GTM venv read-only, or pdftotext.exe if present, else register without text and flag `extract_log.status='no-text'`). Text goes to `content` (FTS) as `item:<id>`
  - Mail: `.eml` (email stdlib) and `.mbox` (mailbox stdlib): one `messages` row per mail (mailbox = label, message_id = Message-ID header, else sha of raw), body text to `content` as `msg:<id>`, attachments SHA-256 to `blobs`/`attachments` and repo/ (same path as repo.py mail P8), attachment text like files
  - Incremental: files key = (source_key, path) + sha256 (changed size/mtime -> re-hash; same sha -> skip); mail key = (mailbox, message_id). The run prints `new=N changed=N same=N dup=N` and only new/changed rows get status 'fetched', so `describe`/`embed` pick up exactly those (Done when (c): 5 new files -> new=5)
  - Audio/video found in <src>: registered with kind media and left to plan 03 (media path); nothing transcribed in 02
  - Describe prompt per project: project.json `describe_prompt` = path of a prompt file in the corpus folder; describe step reads it (plan 02 or 03, needs a hook in describe_course.py -> owner lane decides)
  - Tests: temp folder with 6 files (incl. 1 dup, 1 docx, 1 noise exe), 3 .eml + 1 .mbox of 2 mails, then re-run with 5 new files -> counts exact; never C:\KAS-Corpus\learning
  - Open for the brief: pdf text reader choice; whether attachments count as items or blobs only; mailbox label default (file stem)
- Step 7 plan 02: DONE. kas/importer.py (files + .eml/.mbox, SHA-256 repo copy, dup_of, text: plain/office xml/pdftotext, media registered, attachments = items linked by extra.msg, incremental new/changed/same), kas.py import command, tests/test_importer.py 3 passed, full pytest 71, USING-KAS 'Import files and mail'. Next: plan 03 (media, describe prompt hook, GPU path) on supervisor GO
- Step 7 plan 03 DESIGN (note only; code only after step 5's queue has ended, since it touches describe_course.py/gpu_queue.py):
  1. Describe module per project kind: course corpora (lesson transcripts) keep describe_course.py; generic corpora (files, mail, attachments from plan 02) use describe.py (items + messages, already generic). `kas.py describe` picks by project.json `kind` (course|generic, default generic)
  2. Prompt hook: project.json `describe_prompt` = file name in the corpus folder. describe.py/describe_course.py get one small change: env KAS_DESCRIBE_PROMPT (set by kas.py) replaces the default SYSTEM text when present; absent = today's prompt, so Smart-Leiloes output is unchanged (test: same SYSTEM with no env)
  3. Media: `kas.py media` = audio extract (ffmpeg, as lessons.py does) for items kind=media -> media/<sha16>.opus, then the GPU stages below; keyframes optional (off by default for non-course)
  4. gpu_queue takes `--project P` (default = the current corpus): it sets KAS_CORPUS/KAS_DB the same way as kas.py and runs its normal loop (transcribe -> describe -> verify -> embed) on that corpus; LOG stays per corpus (P/gpu-queue.log), but LOCK becomes the one machine-wide file C:\KAS-Corpus\gpu.lock (today each corpus would get its own), holder JSON gets `project`
  5. One heavy job at a time across projects: every GPU batch of every project takes that single lock; KAS-first rule from CLAUDE.md = a non-KAS project's queue starts only when no KAS queue is running (check lock holder project + a KAS queue PID file), else waits. Overlap check for Done when (d): grep the lock log, no two holders' intervals overlap
  6. GTM end to end, from USING-KAS alone: `kas.py --project GTM-test init` -> `import <folder>` -> `kas.py --project GTM-test queue` (= gpu_queue --project GTM-test --run, detached via Start-Process, log in its corpus) -> `status` until described=embedded=items -> `query "<text>"`. Ask KAS owner before the first GPU run (shared 4090)
  7. Migration: Smart-Leiloes' own lock path moves to the shared one at the rename (step 6, Maya) so there is one lock file; tests for --project env, the shared lock path and the prompt hook with/without env
  DECIDED (supervisor 00:5x): the shared lock moves in plan 03 itself (not at the rename): plan 03 owns lock path + holder `project` + KAS-first, tested together. Brief after step 5's queue ends; until then queue watch only
  LOCK NOTE (13:44, Sofia): today any gpu.lock that is not JSON with a live pid (e.g. owner-Anny's plain-text hold) counts as stale and gets deleted by lock_holder/acquire. Fine for today's owner lock; plan 03's shared lock must NOT delete other projects' locks (unknown/plain-text holder = held, not stale). gpu.hold (331f047, 8bf350a, a0328cc): while C:\KAS-Corpus\learning\gpu.hold exists our lock survives a STOP exit (hold:true JSON) or a crash (dead gpu-Gaia pid) and our next run takes it over; after END.json the queue waits for gpu.hold to go before freeing the lock
- POST-STEP-5: full `pytest tests` sometimes hangs after ~49 tests (2x tonight, one 300 s run seen by the supervisor); each file alone passes, 4 reruns passed. Suspect a lock/sleep test in test_gpu_queue (real wait_lock_free/lock_holder while the live queue holds C:\KAS-Corpus\learning\gpu.lock?)
- Describe fixes: 7fc74fa num_predict 5000; 09eb3de giant-line split (11 lessons' parts change). Redo check: none of the 5 already-described changed lessons was over the context line (421/457/460/472 at cap 2500 with <= 5.8k prompt; 433 at cap 5000 with 6.9k). item:497 (~11.4k old part) must be redone if the 02:57 batch described it with the old split

## Blockers

- kas.db only on Note5 (supervisor/user)

## Notes for the next session

- Tests on DCS4: `.venv/Scripts/python.exe -m pytest -q tests/` = 57 passed. `_course_db` now builds the schema from code (db.py + repo.MIGRATE/TABLES + common.connect), so tests no longer need the live kas.db
- DCS4's ssh default shell is pwsh 7
- DCS4 local mode (auto when COMPUTERNAME=DCS4, or KAS_GPU_LOCAL=1): Ollama 127.0.0.1:11434 with no tunnel, nvidia-smi local. Dry run `KAS_DB=<empty temp db> python kas/gpu_queue.py --status` OK at 17:57 (281 manifest rows, diarized 37/37, lock free)
- Before any DCS4 GPU start: no sshd-session from Note5 (192.168.1.68) is holding 11434 (Note5's gpu.lock lives on Note5's disk, so DCS4's lock can't see it)
- Note5 progress from DCS4 (read-only): Ollama /api/ps expires_at minus keep_alive (32b 30m, 14b 5m) = last call; plus nvidia-smi and the count of ssh sessions from .68. The Ollama server (manual `ollama serve`, since 11-29) writes no request log
- DCS4 GPU is KAS's alone: no gate (default), one job at a time via gpu.lock
- Hard stop (supervisor 19:0x): GPU errors or 3 failed batches in a row -> create gpu-queue.STOP and tell KAS-supervisor-Sofia. On GO send her the --status baseline + PID, then the first batch rate
- 20:44 bug (all modules sent, --limit 10 reached 1-2, the rest marked FAIL) -> STOP, fixed c47fdf4 (describe_slice + END guard: exit 2 'END held' unless undescribed=0 and unembedded=0). Rate ~18 s per fact, 11-14.5 facts per lesson, describe ~21-25 s per lesson
- GPU shared with GTM (CLAUDE.md v04): KAS announces GPU start/end via supervisor -> owner-Anny -> GTM owner. Send the end when END.json lands
- Patches from Python: open(..., newline='') to keep the files' line endings (Sofia nit, c47fdf4)
- POST-STEP-5 (supervisor, not before): OLLAMA_NUM_PARALLEL=1 on DCS4 Ollama (4 slots x ctx keep qwen3:32b at 92 % GPU even at ctx 4096) plus flash-attn / KV q8 (the 11-27 server.log showed FLASH_ATTENTION=true, KV q8_0 for the app; check the env of the manual 'ollama serve' since 11-29). Needs an Ollama restart; then re-check 100 % GPU and maybe go back to bigger verify groups
- Verify ctx (5513343 + fallback): 32b at num_ctx 4096, groups <= 6000 chars, output <= 1000; over/full calls go to the unmodified verify_facts.ask (12288), counted ctx_over/ctx_full in the GPU END verify line. The end chain's verify-all takes the same path
- Before any STOP: one line to the supervisor first
- Ollama on DCS4 (read-only record, 2026-12-01 ~00:00): manual `ollama.exe serve` PID 13916 since 11-29 09:43, parent 18528 gone (no tray app, no scheduled task). Env from the USER environment (none machine-wide): OLLAMA_NUM_PARALLEL=4, OLLAMA_FLASH_ATTENTION=1, OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_KEEP_ALIVE=-1. These are GTM's settings; the brief's Must-not forbids restarting or reconfiguring them, so the NUM_PARALLEL=1 restart (supervisor GO 'b', relayed) is held for the user's direct word or a brief/CLAUDE.md change
- 2026-12-01 00:14 Ollama restart (exception CLAUDE.md v05) denied by the Claude Code permission check before running; nothing changed. Script ready: scratchpad ollama_restart.ps1 (stop ollama + llama-server, USER NUM_PARALLEL=1, restart serve hidden, log gpu-ollama-serve.log, rollback to 4). Never retry around the denial; only the user can run it (`! pwsh -File ...`) or allow it
- 00:34 Ollama NUM_PARALLEL=1 restart cancelled by the user ('skip it'); STOP deleted, queue continued; Ollama untouched
