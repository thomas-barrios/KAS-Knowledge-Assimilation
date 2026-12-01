# Handoff: gpu-Gaia

Updated: 2026-12-01 15:30 · state: RUNNING detached, window closing for the user's restart · supervisor: KAS-supervisor-Sofia · brief: `.planning/prompts/gpu-Gaia-brief.md`

## On restart (do this first)

Paths: `$L='C:\KAS-Corpus\learning'`, repo `D:\Projects\KAS-Knowledge-Assimilation`.

1. Check `$L\END.json`.
2. **END.json exists:** `pwsh -NoProfile -File D:\Projects\KAS-Knowledge-Assimilation\kas-ollama-restart.ps1 -Parallel 4` -> check NUM_PARALLEL=4 and Ollama up (`http://127.0.0.1:11434/api/version`) -> delete `$L\gpu.hold` (queue then frees the lock; if the queue is dead, delete `$L\gpu.lock` too if it is ours) -> tell KAS-owner-Anny (who sends SPOC "KAS GPU free" and "Smart Leilões done", once each) and give Sofia the END.json exit codes and counts. Then check the brief's Done when.
3. **No END.json, queue alive** (python `gpu_queue.py --run`, PID 18564, parent chain detached): re-arm a Monitor on `$L\gpu-queue.log` (GPU END verify, FAIL, Error, Traceback, STOP, END.json, PID exit). No polling.
4. **No END.json, queue dead** (e.g. the machine rebooted): keep `gpu.hold`; check Ollama is up (if not, run the restart script with `-Parallel 1`), no `gpu-queue.STOP`, then
   `Start-Process '<repo>\.venv\Scripts\python.exe' -ArgumentList 'kas/gpu_queue.py','--run','--idle-exit','240' -WorkingDirectory '<repo>' -RedirectStandardOutput "$L\gpu-queue.out.log" -RedirectStandardError "$L\gpu-queue.err.log" -WindowStyle Hidden`. It takes over our hold lock. Tell Sofia.

## State at 15:30

- transcribed 281/281, diarized 37/37, undescribed=9, unembedded=20 of 270, unverified=0, no END.json, no STOP, gpu.hold present, lock = gpu-Gaia pid 18564. Rough ETA for END.json: 16:15-16:30.
- Ollama on 1 slot since 14:54:53 (PID 26208); verify 3.4 s/fact (4 slots: 6.4), qwen3:32b 100% GPU. KAS-Decision8 = keep 32b.
- The 1-slot setting is stored in the USER environment (OLLAMA_NUM_PARALLEL=1), so it survives a reboot until `-Parallel 4` runs. GTM shares this GPU and Ollama.

## Survives closing the window?

- Yes: queue (PID 18564 + child 31136), Ollama serve (26208 + llama-server), gpu.lock, gpu.hold.
- No: this session's Monitor (nobody is told when END.json lands until a session reopens). A machine reboot also kills the queue and Ollama (see step 4).

## Rules

- Restart-script use is the user's exception in CLAUDE.md (v07): 1 slot and back to 4 only; nothing else in Ollama.
- Before any STOP, one line to Sofia. GPU errors or 3 failed batches in a row -> create `gpu-queue.STOP`, tell Sofia.
- Until Fri 16:00 only GPU/CPU jobs (WAS-Decision13). Step 7 plan 03 paused.

## Progress

- [x] 01 queue + lock, transcribe · [x] 02 diarize · [ ] 03 describe + verify + embed (running) · [x] 04 end chain (9491ec7) · Note5 bridge cancelled
- Step 7 plans 01 (kas.py CLI) and 02 (kas/importer.py): done, full pytest 71.

## After step 5 (only on Sofia's GO)

- Step 7 plan 03: (1) `kas.py describe` picks describe_course.py or describe.py by project.json `kind` (default generic); (2) prompt hook env KAS_DESCRIBE_PROMPT from project.json `describe_prompt`, default unchanged; (3) `kas.py media` audio extract; (4) `gpu_queue --project P`; (5) one machine lock `C:\KAS-Corpus\gpu.lock` with `project` in the holder, KAS-first, tested together; (6) GTM end to end from USING-KAS (ask KAS owner before the first GPU run).
- Plan 03 lock must treat unknown or plain-text holders as held, not stale (today they are deleted).
- Full `pytest tests` sometimes hangs after ~49 tests (suspect test_gpu_queue lock/sleep test while the live queue holds the lock); files pass one by one.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-12-01 15:30 | Claude (KAS-gpu-Gaia) | Short restart handoff (user: close all windows); earlier text in revised/gpu-Gaia-v01.md |
| v01 | 2026-12-01 15:19 | Claude (KAS-gpu-Gaia) | Running log of step 5 and step 7 notes |
