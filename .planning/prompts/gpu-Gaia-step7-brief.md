# gpu-Gaia step 7 brief: plan 01, one `kas.py --project <P>` entry and a per-project corpus layout (new files only)

Lane: gpu-Gaia (second brief; the step 5 brief still rules the running queue) · supervisor: KAS-supervisor-Sofia · start: HEAD at GO
Phase budget: 4 pts
Round limit: 2
Model: sonnet. CPU only, no GPU, no Ollama, no paid API. The user's words, 2026-11-30 via the owner: "generalize code so any other project can use KAS tooling to assimilate and manage their own corpus by themselves"; PLAN.md v05 step 7.

## Goal

Another project's session can run KAS tooling on its own corpus with one entry: `python kas/kas.py --project <P> <cmd> [args]`. The entry resolves the corpus folder `C:\KAS-Corpus\<P>` (or `--corpus-root`), sets `KAS_CORPUS` and `KAS_DB` for that project, and runs the existing module for the command as a subprocess, so no existing module changes and the running step 5 queue is untouched. `init` creates the folder layout, an empty `kas.db` with the current schema and a `project.json`; `status` prints counts. Other commands map to existing scripts (`assimilate`, `describe`, `embed`, `query`, `browse`); `import`, `media` and the GPU path come in plans 02–03.

## Done when

- `python kas/kas.py --project T1 --corpus-root <tmp> init` creates `<tmp>\T1\{raw,media,lessons,repo}`, `<tmp>\T1\kas.db` whose table list equals the schema in `kas/db.py` (test compares names), and `<tmp>\T1\project.json` with `name`, `created`, `describe_prompt` (default `null`); a second `init` changes nothing and exits 0
- `python kas/kas.py --project T1 --corpus-root <tmp> status` prints `items=0 described=0 embedded=0` for the new corpus and exits 0
- for every other command, a test checks the subprocess command line and its env: `KAS_CORPUS=<tmp>\T1` and `KAS_DB=<tmp>\T1\kas.db`, never `C:\KAS-Corpus\learning` (mocked subprocess, nothing run)
- `--project` accepts only `[A-Za-z0-9_-]{1,40}`; anything else exits 2 with a message (test)
- `tests/test_kas_cli.py` passes, and the full `python -m pytest tests -q` passes with the earlier count + the new tests
- `docs/USING-KAS.md` gets a section "Start a corpus" (≤ 40 lines): init, status, where files go, what's not built yet

## Must not

- touch the running queue, `gpu.lock`, `gpu-queue.*`, Ollama, or `C:\KAS-Corpus\learning\**` (tests use a temp folder only)
- edit any existing `kas/*.py` or `tests/*.py` file (migrate-Maya edits `kas/config.py` and others in plan 04 at ~07:00); new files only
- open `C:\KAS-Corpus\Infonova\**` or any other project's files
- add a pip dependency (stdlib only)
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- `git reset`, `git add -A`, a bare `git commit` or a force push (always `git commit -m "..." -- <paths>`, then `git pull --rebase --autostash` and push)

## Scope

- `kas/kas.py` (new), `tests/test_kas_cli.py` (new)
- `docs/USING-KAS.md` (the "Start a corpus" section only; migrate-Maya owns "Browse a corpus")
- shared: `.planning/handoff/gpu-Gaia.md` (a "Step 7" part under Next)

## Plans

- 01 entry + per-project layout (this brief) [size: small], now, while the step 5 queue runs on its own; the queue watch comes first: stop step 7 work at once for any queue event

## Decided before launch

- Subprocess per command, env set per project: the modules read `config.py` at import, and `config.py` already honours `KAS_CORPUS` and `KAS_DB`, so no module refactor is needed for plan 01.
- `init` builds the schema by calling `db.connect()` in a subprocess with `KAS_DB` set to the new path (no copy of the schema text).
- Corpus root default `C:\KAS-Corpus`; one folder and one `kas.db` per project, never shared.

## Open questions

none

## Handoff

`.planning/handoff/gpu-Gaia.md`: add "Step 7 plan 01" under Next with its state; keep the `Now:` line about the queue while the queue runs.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v01 | 2026-12-01 01:05 | Claude (KAS-supervisor-Sofia) | Step 7 plan 01: kas.py --project entry, per-project layout, new files only |
