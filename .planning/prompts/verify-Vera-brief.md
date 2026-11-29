# verify-Vera brief: S4-01 option B: a second model pass that drops facts their quote doesn't support

Lane: verify-Vera · supervisor: KAS-supervisor-Sofia · start: 1c4d24a
Phase budget: 5 pts
Round limit: 2
Model: sonnet. There's no paid API. The check runs on DCS4's Ollama (`qwen3:14b`, GTM's instance, read-only), under `gpu.lock`, only while DCS4 is idle.

## Goal

Every labeled fact gets a second check. The model reads the fact, its verbatim `quote` and the transcript lines within ±60 s of `t`, and says whether the transcript supports the claim. Facts that aren't supported, such as "verify the property is occupied" from "don't skip a property because it's occupied", are dropped before the query or embed ever sees them. The user chose this (option B) on 2026-11-29.

## Done when

- `python kas/verify_facts.py --modules 362,371` exits 0 and prints `verified=<n> kept=<k> dropped=<d>` with n = all facts of those modules before the run; the dropped facts are written to `C:\KAS-Corpus\learning\verify-dropped.jsonl` (one JSON per fact: ref, fact, verdict, reason)
- the known bad fact (item:22, lesson 11.1, t 00:19, "verificar se o imóvel está ocupado antes de arrematar") is in `verify-dropped.jsonl` and no longer in `describe.dossier`
- every Module 01 (362) lesson still has ≥ 3 facts after the run (`python kas/describe_course.py --stats --modules 362` = 6 of 6, plus a per-lesson fact count printed by `verify_facts.py --counts`)
- `python kas/describe_course.py query "desocupação" --k 10 --check` still exits 0 with ≥ 5 lines from ≥ 2 lessons of 371
- `python tests/test_verify_facts.py` passes ≥ 4 tests, covering: drop on "contradicted" and "not_stated", keep on "supported", a malformed model answer keeps the fact and logs it (never a silent drop), and an already-verified fact is skipped unless `--redo`
- `verify_facts.py` has a function `verify_refs(con, refs, model, parallel)` that gpu-Gaia can import and call after each describe batch

## Must not

- edit `kas/describe_course.py`, `kas/embed.py`, `kas/lessons.py`, `kas/common.py` (Lara's, closed) or `kas/gpu_queue.py` (Gaia's). Import them. If one needs a change, send the patch to KAS-supervisor-Sofia
- run any DCS4 job without holding `C:\KAS-Corpus\learning\gpu.lock` (taken exclusively, freed after each run) and passing the idle gate (`lessons.gpu_util() <= 10` on 5 checks 60 s apart)
- edit, restart or reconfigure GTM code, venvs, runs, Ollama settings or models
- call a paid API
- run on modules other than 362 and 371. The full course comes later, through Gaia's queue
- print or log `C:\KAS-Corpus\secrets\*` or tokens
- commit media, DBs, corpus data or secrets
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- push, deploy, send or share anything
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- `kas/verify_facts.py` (new)
- `tests/test_verify_facts.py` (new)
- corpus (not git): `C:\KAS-Corpus\learning\verify-*.log`, `C:\KAS-Corpus\learning\verify-dropped.jsonl`, `C:\KAS-Corpus\learning\gpu.lock` (take and free only)
- shared: `C:\KAS-Corpus\learning\kas.db` (only `describe.dossier` of modules 362/371, and only by removing facts or adding a `check` field to them; short transactions; retry on "database is locked")
- shared: `.planning/handoff/verify-Vera.md` (this lane's own file)

## Plans

- 01 verify_facts.py + tests + run on 362/371 [size: small]: S4B-01 (bad fact dropped), S4B-02 (≥ 3 facts per 362 lesson), S4B-03 (query still passes), S4B-04 (tests)

## Decided before launch

- One model call per lesson, not per fact. The prompt holds the lesson title plus, for each fact, id, text, quote and the transcript window (lines within ±60 s of t). The answer is JSON `[{id, verdict: supported|contradicted|not_stated|partial, reason}]` with a schema via `common.chat_json`. If a lesson's facts plus windows exceed `MAX_INPUT`, split into several calls.
- Keep only `supported`. Drop `contradicted`, `not_stated` and `partial`. A fact the model doesn't return, or a malformed answer, is kept with `check: "unverified"` and logged; never dropped silently.
- Kept facts get `"check": "supported"` added inside the fact object in `describe.dossier`. Facts already carrying `check` are skipped unless `--redo`.
- Prompt: Portuguese (Brazil). The checker is strict: "supported" only if the transcript says it, not if it's implied by the opposite. Temperature 0.
- Model `qwen3:14b`, `--parallel 1` (parallel 2 gave empty answers before), keep_alive 5m. Ollama through your own ssh tunnel: `ssh -N -L 11438:127.0.0.1:11434 dcs4`, `OLLAMA_HOST=http://127.0.0.1:11438`. Stop it when you're done.
- After the run, re-embed the changed facts: call `embed.py --refs facts:<ref>` for the refs whose facts changed (under the same lock). Transcripts don't change.
- Runs longer than ~10 min go detached with `Start-Process`, logging to `C:\KAS-Corpus\learning\verify-run.log`. The 362/371 run (11 lessons) should take about 5 min.
- Integration into the full course is gpu-Gaia's job: she calls `verify_refs` after each describe batch. Your function's signature is the contract. Keep it as written in Done when.

## Open questions

none

## Handoff

`.planning/handoff/verify-Vera.md` (format: `~/.claude/templates/handoff.md`). Update it at the end of the plan, before any pause, and when the usage watch asks you to save.
