# check-Cora brief: PLAN.md step 5 acceptance: corpus reconciliation and a citation spot-check tool

Lane: check-Cora · supervisor: KAS-supervisor-Sofia · start: 05febe5
Phase budget: 2 pts
Round limit: 2
Model: sonnet. It's read-only over the corpus: no GPU and no API.

## Goal

One read-only script answers PLAN step 5's done-when at any moment. It gives lesson counts per slug at every stage, matched against the courses page tree, and a random sample of 10 citations with the transcript text at each cited time, so a human or tester can judge them.

## Done when

- `python kas/check_corpus.py counts` exits 0 and prints one row per slug (5 slugs) with columns `tree video lesson_json mp4 manifest transcript registered md described embedded`, plus a TOTAL row. tree = lessons in `tree.json`; video = tree lessons with videoId
- `python kas/check_corpus.py counts --strict` exits 1 while any stage is short of `video` and 0 when all match (proved by a test on a temp fixture DB and tree)
- `python kas/check_corpus.py cite --n 10 --seed 1` prints 10 facts, each with lesson title, `@mm:ss`, the fact text and the transcript lines within ±60 s, and exits 0 (on the facts that exist now: modules 362 and 371)
- `python -m pytest tests/test_check_corpus.py -q` exits 0 (or the test functions run directly, if pytest is missing), with at least 4 tests
- the script opens `kas.db` read-only (`file:...?mode=ro` URI), checked by a test

## Must not

- write to `kas.db`, the corpus, DCS4 or any running job. This script is read-only
- edit any other `kas/*.py`. Import from them only
- print or log `C:\KAS-Corpus\secrets\*`, tokens or raw download URLs (the lesson URL from `lesson.json` is fine; strip query strings)
- commit media, DBs, corpus data or secrets
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- push, deploy, send or share anything
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- `kas/check_corpus.py` (new)
- `tests/test_check_corpus.py` (new), `tests/fixtures/check_corpus/**` (new, tiny text fixtures only)
- shared: `.planning/handoff/check-Cora.md` (this lane's own file)

## Plans

- 01 counts per slug and stage, with --strict [size: small]: S5-C1, S5-C2
- 02 cite sampler [size: small]: S5-C3

## Decided before launch

- Sources: tree = `raw\curseduca\<slug>\tree.json`; lesson_json = `raw\curseduca\<slug>\*\*\lesson.json`; mp4 = the file named in `lesson.json` `file` that exists; manifest = `media\manifest.jsonl` rows (ok/dup) by lesson id; transcript = `media\transcripts\<audio stem>.json`; registered = `items` with kind transcript and `extra.lesson.id`; md = `lessons\<slug>\<module>\<id>.md`; described = `describe` rows for those refs; embedded = distinct `embed.ref` for those refs.
- Lessons without video (videoId null) count in `tree`, not in `video`. `--strict` compares every stage to `video`.
- cite: draws facts from `describe.dossier` JSON (`{category: [{text, lesson, t}]}`, as `describe_course.py` writes it) with a fixed seed. The transcript window comes from `content.text` lines `[mm:ss ...]`.
- Output is plain text, one row per line, so the supervisor can parse it by script.

## Open questions

none

## Handoff

`.planning/handoff/check-Cora.md` (format: `~/.claude/templates/handoff.md`). Update it at the end of every plan, before any pause, and when the usage watch asks you to save.
