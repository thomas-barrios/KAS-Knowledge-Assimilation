# media-Mila brief: PLAN.md step 5 media: audio and keyframes for every fetched lesson, ahead of the GPU queue

Lane: media-Mila · supervisor: KAS-supervisor-Sofia · start: 05febe5
Phase budget: 3 pts
Round limit: 2
Model: sonnet. This is a CPU-only job on Note5: no GPU and no paid API.

## Goal

Every lesson the fetch has finished (its `lesson.json` exists) gets 16 kHz Opus audio and keyframes, plus one `ok` or `dup` row in `media\manifest.jsonl`, as soon as possible. That way gpu-Gaia's transcribe queue never runs dry.

## Done when

- after the fetch log shows `ALL DONE`: the number of `lesson.json` files with a `file` field (videos) under `C:\KAS-Corpus\learning\raw\curseduca` equals the number of manifest rows with status ok or dup (one per lesson id), checked with a one-line Python count printed as `media=<N> of <N>`
- `C:\KAS-Corpus\learning\media-all.log` has 0 lines with `error`, `failed` or `Traceback` that aren't followed by a successful retry of the same lesson id
- C: free space stayed above 40 GB at every check (logged once per slug)

## Must not

- edit any code (`kas/**`). This lane only runs `python kas/lessons.py media --slug <slug>`. If a lesson fails twice, write it in the handoff Blockers and send KAS-supervisor-Sofia the error's first line
- touch videos (they stay; `media` hard-links them), the fetch (PID 17244), `kas.db`, `media\transcripts`, or `D:\KAS-Work`
- run two `media` processes at once (they'd both append to manifest.jsonl)
- use the GPU, DCS4 or any API
- print or log `C:\KAS-Corpus\secrets\*` or raw download URLs
- commit media, DBs, corpus data or secrets
- write outside `## Scope`
- push, deploy, send or share anything
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- corpus (not git): `C:\KAS-Corpus\learning\media\audio\**`, `C:\KAS-Corpus\learning\media\frames\**`, `C:\KAS-Corpus\learning\media\tmp\**`, `C:\KAS-Corpus\learning\media\manifest.jsonl` (the only writer), `C:\KAS-Corpus\learning\media-*.log`
- shared: `.planning/handoff/media-Mila.md` (this lane's own file)

## Plans

- 01 media for all fetched slugs, following the fetch [size: trivial]: S5-M1 (media=N of N after ALL DONE)

## Decided before launch

- Order: modulos-mentoria-dza (fetched), imersao-turma39 (fetched), imersao-turma38, modulos-bonus, outros (still fetching). `cmd_media` skips lessons already in the manifest and lessons without `lesson.json`, so it's safe to re-run on a slug while the fetch adds lessons. The fetch writes `lesson.json` only after the MP4 is complete.
- Loop: one detached `Start-Process` pwsh loop runs `lessons.py media --slug <s>` for each slug in order. It repeats the whole pass every 10 min until the fetch log has `ALL DONE` and a final pass adds 0 rows. Log to `C:\KAS-Corpus\learning\media-all.log`. Stop the loop if C: free drops below 40 GB, and tell the supervisor.
- Modules 362 and 371 are already done (label-Lara); the skip handles them.
- CPU: one ffmpeg at a time (laptop). The fetch running in parallel is fine.

## Open questions

none

## Handoff

`.planning/handoff/media-Mila.md` (format: `~/.claude/templates/handoff.md`). Update it at the end of the plan, before any pause, and when the usage watch asks you to save.
