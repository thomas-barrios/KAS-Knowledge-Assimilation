# Handoff: gpu-Gaia

Updated: 2026-12-01 15:55 · state: only open KAS session; waiting for END.json · reports to: SPOC (owner-Anny and the others are closed) · brief: `.planning/prompts/gpu-Gaia-brief.md`

## Next: GPU end steps

Queue: PID 18564, detached. One background wait (END.json or PID gone), no polling; a new session re-creates it.

**When `C:\KAS-Corpus\learning\END.json` exists**, in order (repo `D:\Projects\KAS-Knowledge-Assimilation`):

```powershell
$L='C:\KAS-Corpus\learning'
Get-Content "$L\END.json" -Raw                                   # note each step's exit code and counts
pwsh -NoProfile -File D:\Projects\KAS-Knowledge-Assimilation\kas-ollama-restart.ps1 -Parallel 4
[Environment]::GetEnvironmentVariable('OLLAMA_NUM_PARALLEL','User')   # must be 4
Invoke-RestMethod http://127.0.0.1:11434/api/version                  # Ollama up
Remove-Item "$L\gpu.hold"                                             # only after the two checks pass
Get-Content "$L\gpu.lock" -ErrorAction SilentlyContinue               # gone; if the queue is dead and it names gpu-Gaia, delete it
```

Then: tell SPOC "KAS GPU free" (once) with the END.json exit codes and counts; run the brief's Done when checks; tell SPOC "Smart Leilões done" (once) only when true (step 5: Done when pass; say that Sofia's final audit and the tester have not run if so); commit this handoff; stop.

**Queue dead without END.json** (e.g. reboot): keep `gpu.hold`; Ollama up (else the restart script with `-Parallel 1`), no `gpu-queue.STOP`, then
`Start-Process 'D:\Projects\KAS-Knowledge-Assimilation\.venv\Scripts\python.exe' -ArgumentList 'kas/gpu_queue.py','--run','--idle-exit','240' -WorkingDirectory 'D:\Projects\KAS-Knowledge-Assimilation' -RedirectStandardOutput 'C:\KAS-Corpus\learning\gpu-queue.out.log' -RedirectStandardError 'C:\KAS-Corpus\learning\gpu-queue.err.log' -WindowStyle Hidden`

## State at 15:48

- transcribed 281/281, diarized 37/37, undescribed=6, unembedded=23 of 270, unverified=0, no STOP, gpu.hold present, lock gpu-Gaia 18564. ETA END.json 16:20-16:45.
- Ollama on 1 slot (setting is in the USER environment, survives reboot until `-Parallel 4`). GTM shares this GPU and waits on `gpu.hold`.

## Rules

- Restart script: the user's exception in CLAUDE.md v07 (1 slot and back to 4 only); nothing else in Ollama.
- GPU errors or 3 failed batches in a row: create `gpu-queue.STOP`, tell SPOC.
- Until Fri 16:00 only GPU/CPU jobs (WAS-Decision13). Step 7 plan 03 paused.

## Progress

- [x] 01 queue + lock, transcribe · [x] 02 diarize · [ ] 03 describe + verify + embed (running) · [x] 04 end chain (9491ec7)
- Step 7 plans 01 and 02 done (full pytest 71).

## After step 5 (only on a GO)

- Step 7 plan 03: (1) `kas.py describe` picks describe_course.py or describe.py by project.json `kind` (default generic); (2) env KAS_DESCRIBE_PROMPT from project.json `describe_prompt`; (3) `kas.py media` audio extract; (4) `gpu_queue --project P`; (5) one machine lock `C:\KAS-Corpus\gpu.lock` with `project` in the holder, KAS-first, unknown holders = held; (6) GTM end to end from USING-KAS (ask the KAS owner before the first GPU run).
- Full `pytest tests` sometimes hangs after ~49 tests while the live queue holds the lock; files pass one by one.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v03 | 2026-12-01 15:55 | Claude (KAS-gpu-Gaia) | Exact end commands, report to SPOC (user: close them all); earlier text in revised/gpu-Gaia-v02.md |
| v02 | 2026-12-01 15:30 | Claude (KAS-gpu-Gaia) | Short restart handoff |
| v01 | 2026-12-01 15:19 | Claude (KAS-gpu-Gaia) | Running log of step 5 and step 7 notes |
