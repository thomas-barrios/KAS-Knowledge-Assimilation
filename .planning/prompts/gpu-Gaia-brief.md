# gpu-Gaia brief: PLAN.md step 5 GPU queue: keep DCS4 busy while GTM leaves it idle (transcribe, diarize, label, embed)

Lane: gpu-Gaia · supervisor: KAS-supervisor-Sofia · start: 05febe5
Phase budget: 10 pts
Round limit: 2
Model: sonnet. There's no paid API. Everything runs on DCS4 (GTM's venvs and Ollama, used read-only) and is free.

## Goal

Every fetched lesson outside Modules 362 and 371 gets transcribed (large-v3, auto language), registered and written as lesson.md. Immersions (`imersao-*`) also get speaker labels. Once step 4 is done, all of them get labeled facts and embeddings. All of it runs through one GPU queue, so DCS4 is never idle while GTM is idle and work is waiting.

## Done when

- `python kas/gpu_queue.py --status` prints `transcribed=<N> of <N>` where N = manifest rows with status ok, and every one of them has `media\transcripts\<stem>.json` and a registered transcript item in `kas.db`
- `python kas/gpu_queue.py --status` prints `diarized=<M> of <M>` where M = transcripts of slugs `imersao-turma38-mentoriadza` + `imersao-turma39-mentoriadza`
- `python kas/describe_course.py --stats --all` prints `lessons_described=<N> of <N>` (all registered transcripts; `--all` added by label-Lara round 2), run only after `.planning/handoff/label-Lara.md` says step 4 is done
- `python kas/embed.py --query "desocupação" --k 5` exits 0 after the full embed
- `python kas/lessons.py search "plano de ação"` still prints `1.1 - O plano @00:00`
- `C:\KAS-Corpus\learning\gpu-queue.log` shows 0 GPU jobs started while `gpu.lock` was held by another lane

## Must not

- edit, run, restart or reconfigure GTM code, venvs, runs, Ollama settings or models (no `ollama pull/rm/create`). Use GTM's venvs and Ollama read-only (one exception, user's direct word 2026-11-30 23:58, CLAUDE.md v05: restart DCS4's `ollama serve` once with `OLLAMA_NUM_PARALLEL=1`, every other setting unchanged, at a batch boundary)
- start any DCS4 GPU job unless the GPU-idle test passes (`lessons.gpu_util() <= 10` on 5 checks 60 s apart) and `C:\KAS-Corpus\learning\gpu.lock` is free
- run a GPU batch whose estimated GPU wall time is over 10 min (transcribe ≈ audio / 80, so ≤ about 13 h of audio or 40 lessons; describe ≈ 25 s per lesson, so ≤ 24 lessons; diarize by measured speed). Recheck idle between batches, so GTM gets its GPU back within about 10 min (changed by the supervisor at 12:50: the old 60-min-of-audio cap meant 40 s of GPU work per 5-min gate)
- edit `kas/lessons.py`, `kas/describe_course.py`, `kas/embed.py`, `kas/common.py` or `kas/curseduca.py` (label-Lara and the fetch own them). Import and call them instead. If one needs a change, send the patch to KAS-supervisor-Sofia
- touch the fetch (PID 17244), Lara's jobs, or `media\manifest.jsonl` (media-Mila owns it). Read only
- run `media`, write audio or frames, or call a paid API
- print or log `C:\KAS-Corpus\secrets\*`, HF_TOKEN, tokens or raw download URLs
- commit media, DBs, corpus data or secrets
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- push, deploy, send or share anything
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- `kas/gpu_queue.py` (new: lock + idle gate + batch loop over transcribe, diarize, describe, embed; calls lessons.py, register.py, describe_course.py, embed.py)
- `kas/diarize.py` (path/args only, to run on DCS4 with GTM's venv-diar)
- `tests/test_gpu_queue.py`
- `kas/note5_bridge.ps1` (new, plan 04)
- DCS4 (not git, plan 04): `C:\KAS-Corpus\learning
ote5\**` (mirror and control folder)
- corpus (not git): `C:\KAS-Corpus\learning\media\transcripts\**`, `C:\KAS-Corpus\learning\lessons\**` (lessons outside 362/371), `C:\KAS-Corpus\learning\gpu.lock`, `C:\KAS-Corpus\learning\gpu-*.log`, DCS4 `D:\KAS-Work\**`
- shared: `C:\KAS-Corpus\learning\kas.db` (register/describe/embed rows; short transactions; on "database is locked", retry after 5 s, up to 12 times)
- shared: `.planning/handoff/gpu-Gaia.md` (this lane's own file)

## Plans

- 01 gpu_queue.py and the transcribe queue [size: small]: S5-G1 (lock + idle gate + batch loop, tested), S5-G2 (all manifest ok rows transcribed, registered, lesson.md)
- 02 diarize immersions [size: small]: S5-G3 (turma38 and turma39 diarized, speakers in lesson.md)
- 03 label + embed the full course [size: small]: S5-G4 (describe_course on all, after step 4 done), S5-G5 (embed all, query works)
- 04 Note5 bridge + end-of-run chain [size: small]: S5-G6 (bridge mirrors status to DCS4 every 2 min and applies a STOP file from DCS4), S5-G7 (after the last batch the queue runs the end chain and writes END.json)

## Decided before launch

- Plan 04 (user, 2026-11-30: "close/migrate all terminal KAS sessions to DCS4"; the queue and kas.db stay on Note5 until step 5's audit). DCS4 can't reach Note5: port 22 is closed by Note5's firewall (Public Wi-Fi profile) and SMB is closed too. So Note5 pushes, and DCS4 only reads:
  - `kas/note5_bridge.ps1`, started detached with Start-Process on Note5. Every 120 s it copies these to DCS4 `C:\KAS-Corpus\learning\note5\` over `scp dcs4:`: `gpu-queue.log` (the last 500 lines), `gpu_queue.py --status` output (as status.txt), gpu.lock, `Get-Date`, the queue PID alive yes/no, and C: free GB. It also reads DCS4 `note5\control\STOP` (via `ssh dcs4 Test-Path`), and if that exists it creates the local `gpu-queue.STOP`, which ends the queue after the current batch. It touches nothing else and exits when END.json has been mirrored and 10 more min have passed. It logs to `C:\KAS-Corpus\learning\note5-bridge.log`.
  - End chain in gpu_queue.py: when describe/verify/embed have no work left, run in order, under the lock: `verify_facts.py --all` (facts with no check yet, 32b), `verify_facts.py --guard-only --all`, re-embed changed facts, `check_corpus.py counts --strict` (save the output), `check_corpus.py cite --n 10` (save the output), then `describe_course.py query "desocupação" --k 10 --check` (S4B-03 rerun). Write `C:\KAS-Corpus\learning\END.json` with each step's exit code and counts, and exit. The supervisor reviews the citations and runs the tester. The kas.db switchover isn't part of this.
  - Start the bridge now; it must not touch the running queue. The end chain reaches the running queue through your usual restart between batches.

- GPU lock: `C:\KAS-Corpus\learning\gpu.lock`, created exclusively before each DCS4 GPU batch and holding `{lane, pid, started}`. Delete it after the batch. It's stale if the pid is dead on Note5; then delete it and log the fact. label-Lara takes the same lock by hand for her remaining GPU stages.
- Order: transcribe first. Slug order: modulos-mentoria-dza (148 outside 362/371), imersao-turma39, imersao-turma38, modulos-bonus, outros. A slug's lessons join the queue as media-Mila adds them to the manifest. Between batches, re-pack new audio with `lessons.cmd_gpu_pack`, which skips audio that's already transcribed.
- Transcribe per batch is the same path as `lessons.cmd_transcribe_dcs4` (pack → idle gate → `transcribe.py` on DCS4 → unpack → `register.main()` → `cmd_md`), wrapped with the lock and a batch limit. Never with turbo, never with a forced language.
- Diarize: GTM's `D:\Projects\data\venv-diar` on DCS4, read-only, with HF_TOKEN from the DCS4 user environment (never printed). It writes `<stem>.diar.json` next to the transcript. lesson.md gets `[Sn]` speaker tags via a re-run of `cmd_md`. If md has no speaker support, add the tags in `gpu_queue.py` post-processing only; lessons.py stays untouched.
- Describe + embed start only after `.planning/handoff/label-Lara.md` shows step 4 done (Done when all ticked). Until then, transcribe and diarize keep the GPU busy.
- Ollama: an ssh tunnel this lane opens on port 11436 (Lara uses 11435), `OLLAMA_HOST=http://127.0.0.1:11436`, parallel 2, keep_alive 5m.
- GTM needs the GPU (util > 10 % from a non-KAS process while idle between batches): wait, never kill or pause GTM.
- Run length: anything over ~10 min runs detached with `Start-Process`, logging to `C:\KAS-Corpus\learning\gpu-queue.log`.

## Open questions

none

## Handoff

`.planning/handoff/gpu-Gaia.md` (format: `~/.claude/templates/handoff.md`). Update it at the end of every plan, before any pause, and when the usage watch asks you to save.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-11-30 23:59 | Claude (KAS-supervisor-Sofia, on the user's direct word "(b) Restart now") | Must not: one-time exception to restart Ollama with OLLAMA_NUM_PARALLEL=1 |
| v01 | 2026-11-29 | Claude (KAS-supervisor-Sofia) | Earlier history (plans 01–04) |
