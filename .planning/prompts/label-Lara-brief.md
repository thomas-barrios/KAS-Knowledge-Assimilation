# label-Lara brief: PLAN.md step 4: label and embed course lessons so "desocupação" returns cited facts

Lane: label-Lara · supervisor: KAS-supervisor-Sofia · start: 287092e
Phase budget: 12 pts
Round limit: 2
Model: worker on sonnet. No paid API anywhere in this run: labeling uses the local Ollama on DCS4 (`qwen3:14b`) and embedding uses `bge-m3`, so the money cost is 0. If the work ever needs a paid API, stop and write it in the handoff's Blockers.

## Launch gate (the supervisor checks this before GO)

- PLAN.md step 3 must pass first: `python kas/lessons.py search "<phrase heard in lesson 1.1>"` prints `@mm:ss`. The supervisor runs this check once `transcribe-dcs4` (PID 23192) logs `wrote N lesson.md`. Until then the lane is not launched.
- DCS4 GPU belongs to GTM first. Every GPU stage in this lane waits until the DCS4 GPU is at or below 10 % for 5 checks 60 s apart, using the same test as `lessons.py gpu_util` / `transcribe-dcs4`. Only one GPU job runs at a time, and the full-course fetch (PID 17244) is not a GPU job.

## Goal

Every lesson of Module 01 (362) and Module 11 Desocupação (371) gets labeled facts. Each fact is `{text, lesson, t}` (t = `mm:ss` in that lesson). Facts and transcripts get bge-m3 embeddings. A query prints facts, each citing the lesson and time.

## Done when

- `python kas/describe_course.py --stats` prints `lessons_described=<N> of <N>`, where N = transcript items of modules 362 + 371 in `kas.db`, and N >= 10
- `python kas/describe_course.py query "desocupação" --k 10` exits 0 and prints at least 5 lines matching `^.+ @\d+:\d\d\s` that come from at least 2 different lessons of module 371
- every `@mm:ss` printed by that query is no later than the last `[mm:ss` timestamp in that lesson's transcript (the query run with `--check` exits 0 and prints `citations_valid=<K> of <K>`)
- `python kas/embed.py --query "desocupação" --k 5` exits 0 and prints 5 hits, at least 3 of them from module 371
- `python kas/lessons.py search "<phrase heard in lesson 1.1>"` still prints `@mm:ss` (step 3 not broken)

## Must not

- edit, run, restart or reconfigure anything of GTM: its code, venvs, runs, Ollama settings or models (no `ollama pull`, `rm` or `create`). Use DCS4's Ollama only by HTTP, and only while the GPU-idle test passes
- run any GPU stage while the DCS4 GPU is busy, or two GPU jobs at once
- call a paid API (Anthropic, OpenAI, any cloud LLM)
- edit `kas/describe.py`, `kas/curseduca.py`, or the running jobs (PIDs 17244, 23192), and never kill a process you did not start
- print or log `C:\KAS-Corpus\secrets\*`, tokens, cookies or raw download URLs
- commit media, DBs, corpus data or secrets (guards in `.claude/run-watch.json`)
- delete, skip or weaken a test or check, widen a limit, or re-record a baseline
- write outside `## Scope`
- push, deploy, send, share, or write outside the repo and the corpus folders listed in Scope
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- `kas/describe_course.py` (new: a copy of `describe.py` with the course-auction prompt)
- `kas/embed.py` (only: limit to given refs, include fact refs; keep the GTM behaviour as the default)
- `kas/lessons.py` (only: running `media`, transcribe and register for module 371; small flags, no rewrite)
- `kas/common.py` (only: an `OLLAMA_HOST` / keep_alive tweak, if needed)
- `tests/**`
- corpus (not git): `C:\KAS-Corpus\learning\kas.db`, `C:\KAS-Corpus\learning\media\**`, `C:\KAS-Corpus\learning\lessons\**`, `C:\KAS-Corpus\learning\*.log`; DCS4 `D:\KAS-Work\**`
- shared: `.planning/handoff/label-Lara.md` (this lane's own file)

## Plans

- 01 describe_course.py on Module 01 [size: small]: S4-01 (6 lessons described, facts with t), S4-02 (`--stats`)
- 02 Module 11 media, transcribe and register, then describe [size: small]: S4-03 (module 371 lesson.md with @mm:ss), S4-04 (module 371 described)
- 03 embed and query [size: small]: S4-05 (embed.py over the transcripts and facts of 362+371), S4-06 (query "desocupação" with `--check`)

## Decided before launch

- Why Module 11: Module 01 is intro material and never covers desocupação, so the done query needs Module 11 (371: 11.x Desocupação amigável and judicial). Module 11 goes through the step 3 pipeline in plan 02 (`lessons.py media` → transcribe-dcs4 → register → lesson.md). Its MP4s are already fetched.
- Where facts live: in the existing `describe` table, one row per lesson ref. `summary` holds 2–4 sentences, `key_points` holds up to 5 items, and `dossier` holds JSON `{concepts, legal_refs, procedures, checklists, figures, risks, examples}`, each a list of `{text, lesson, t}`. `model` = `qwen3:14b`. `client` / `gtm_value` / `company` stay empty. No schema change.
- Prompt: Portuguese (Brazil). It describes an analyst who catalogs a real-estate auction course (leilões de imóveis: extrajudicial, judicial, CEF, desocupação). Use only facts from the transcript; never invent laws, article numbers, values or dates. `t` = the `[mm:ss` stamp of the transcript line the fact comes from. `lesson` = the lesson title from `items.extra.lesson`.
- Long transcripts: split at `MAX_INPUT` on line boundaries, label each part, then merge the lists and drop exact duplicate texts.
- Dedup: SHA-256 dedup before labeling (PLAN rule). Skip a transcript whose `content` hash has already been described.
- Ollama access: `$env:OLLAMA_HOST` = an ssh tunnel to DCS4 (`ssh -N -L 11435:127.0.0.1:11434 dcs4`, then `OLLAMA_HOST=http://127.0.0.1:11435`), started and stopped by this lane. Parallel is 2 at most. keep_alive is 5m, so the model unloads soon after the lane stops.
- Embedding: `embed.py` with `bge-m3`. Refs = the transcript `item:` refs of 362+371, plus one text per lesson built from its facts (so a fact hit cites lesson and t). The GTM default (all work_refs) stays unchanged.
- Query output: one line per fact, `<lesson title> @mm:ss  <fact text>  [<category>]`. Ranking comes from embedding similarity over fact texts. `--check` validates every t against the transcript's last stamp.
- Immersions, bonus and other modules are out of scope (that's step 5).
- Run length: anything over ~10 min (transcribe, describe, embed) runs detached with `Start-Process` and logs to `C:\KAS-Corpus\learning\label-*.log`.
- A paid API is never used (see the header line). If the local model's quality is too low after plan 01 (fewer than 3 facts per lesson, or invented article numbers in a 5-fact spot check), write it in the handoff Blockers and stop. Do not switch models or providers.

## Open questions

none

## Handoff

`.planning/handoff/label-Lara.md` (format: `~/.claude/templates/handoff.md`). Update it at the end of every plan, before any pause, and when the usage watch asks you to save.
