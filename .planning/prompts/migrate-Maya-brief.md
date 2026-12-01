# migrate-Maya brief: plan 05 (now) a read-only corpus browser; plan 04 (on GO ~07:00) rename the corpus to Smart-Leiloes and move its videos to D:

Lane: migrate-Maya · supervisor: KAS-supervisor-Sofia · start: HEAD at GO
Phase budget: 4 pts
Round limit: 2
Model: sonnet. CPU and disk only: no GPU, no Ollama, no paid API. The user's words, 2026-11-30 via the owner: "learning folder, rename it to Smart-Leiloes", and "KAS 1" (videos C: → D:, keep kas.db paths valid, verify before deleting the C: copy). PLAN.md v05 steps 6 and 6b.

## Goal

The Smart Leilões corpus lives at `C:\KAS-Corpus\Smart-Leiloes` instead of `C:\KAS-Corpus\learning`, and every path that names it (code, tests, scripts, docs and the absolute paths stored in `kas.db`) points to the new name. The 282 videos then move to `D:\KAS-Corpus\Smart-Leiloes\media\videos`, with a junction left at the C: location, and the C: copy is deleted only after a full hash check.

## Plan 05 now: corpus browser (user, 2026-12-01 via owner: "create a very simple and rudimentar UI for navigating into the index and corpus")

Start now; it must be done before the plan 04 GO (~07:00). If it isn't, stop it, write the state in the handoff, and plan 04 goes first. One stdlib-only file `kas/browse.py` (no pip installs): `python kas/browse.py --db <path> [--port 7790]` serves one page on `127.0.0.1` only. It opens the DB with `file:<path>?mode=ro` (never `immutable=1`: the GPU queue writes kas.db now, and immutable shows stale pages) and holds no long read transaction: one short query per request, connection opened and closed per request, so a WAL checkpoint is never pinned and discovers tables: full-text search over FTS5 tables, filters on columns named like source/date/sender/client when they exist, an item page (text, metadata, file path), a people list when a people/persons table exists, and paging. Plain HTML, no JS framework. Two DBs: kas.db and GTM's `C:\KAS-Corpus\Infonova\_index\infonova-index.db` (11.4 GB, WAL, GTM writes it; CLAUDE.md v06 allows read-only access). Same rules for both: mode=ro never immutable, short queries, connection per request, no writes. Open nothing else under `C:\KAS-Corpus\Infonova\**` and no other project's files; don't copy the Infonova DB.

## Plan 04 prep (now, before the GO; no live changes)

Dry run only: (1) per-folder file counts and bytes of `C:\KAS-Corpus\learning` into `migrate-counts-rename-pre.csv`; (2) a consistent copy of kas.db made with the SQLite backup API (`src` opened mode=ro, short) into `D:\KAS-Workename-dryrun\kas.db`, then the MG-08 rewrite SQL run on that copy only, with counts per form before/after (0 left) and `integrity_check` = ok; (3) the MG-09 file list (grep hits, file:line) and the exact edits as a patch file `D:\KAS-Workename-dryrun\paths.patch`, not applied; (4) a timed script `kas-rename.ps1` (repo root, in Scope) that does MG-07–MG-09 in order with a stop on the first failed check, tested with `-WhatIf`. Never write to the live corpus, kas.db or code paths before the GO. Delete the dry-run copy after the GO run passes.

## Start rule (plan 04)

Start only on KAS-supervisor-Sofia's GO, sent after step 5's audit. Before touching anything, check that no `gpu_queue.py`, `describe_course.py`, `verify_facts.py` or `embed.py` process runs, that `C:\KAS-Corpus\learning\gpu.lock` is absent, and that nothing has `kas.db` open (rename `kas.db` to itself as a test). If any check fails, stop and tell the supervisor.

## Done when

- MG-12 browser: `python kas/browse.py --db C:\KAS-Corpus\learning\kas.db` serves `http://127.0.0.1:7790/`; a search for `desocupação` returns ≥ 1 hit in < 2 s (time printed); one item page shows its text and `local_path`; kas.db's size and mtime before and after a 5-minute test are equal apart from the queue's own writes (and browse.py contains no INSERT/UPDATE/DELETE/CREATE and no `immutable`, grep = 0; every `sqlite3.connect` is closed within the same request handler, checked by a test that counts open connections = 0 after 20 requests); `tests/test_browse.py` (temp DB with an FTS5 table, no network beyond 127.0.0.1) passes and full pytest passes; the same with `--db C:\KAS-Corpus\Infonova\_index\infonova-index.db`: a search for a person's surname that exists in it returns ≥ 1 hit in < 2 s (time printed; if its FTS can't do that, report the table/index it lacks; don't build one), and its size/mtime show no change caused by browse.py; both left running detached (ports 7790 kas.db, 7791 Infonova; `Start-Process`, log `C:\KAS-Corpus\learningrowse*.log`) with their PIDs in the handoff
- MG-07 rename: `Test-Path C:\KAS-Corpus\learning` is False and `C:\KAS-Corpus\Smart-Leiloes` holds the same file count and bytes per top folder as before (counts before/after in `migrate-counts-rename.csv`)
- MG-08 db paths: in a backup-first transaction, every `C:\KAS-Corpus\learning\` prefix in `items.local_path`, `items.repo_path`, `items.extra` and `blobs.repo_path` becomes `C:\KAS-Corpus\Smart-Leiloes\` (before: 880 + 880 + 281 + 954 rows, recount at start); after: 0 rows contain `KAS-Corpus\learning`, `PRAGMA integrity_check` = ok, and 100 sampled `local_path` values `Test-Path` True. The backup `kas.db.pre-rename` stays next to kas.db
- MG-09 code: `C:\KAS-Corpus\learning` (any slash form) appears in 0 files under `kas/`, `tests/`, `*.ps1`, `PLAN.md`, `CLAUDE.md`, `.claude/*.json` (grep, `__pycache__` excluded); `python -m pytest tests -q` passes with the same count as before (60 at the time of writing); `kas/gpu_queue.py --status` prints the same numbers as before the move; `kas/check_corpus.py counts --strict` exits 0
- MG-10 videos: D: free space checked right before (≥ 230 GB, else stop). Copy with `robocopy /E /Z /R:3 /W:10 /NP` (detached, log `D:\KAS-Corpus\Smart-Leiloes\migrate-videos.log`). Then 282 of 282 mp4 on D: with size and SHA-256 equal to `store-verify.csv` (written to `D:\KAS-Corpus\Smart-Leiloes\videos-verify-d.csv`, 282 rows, all `match=True`)
- MG-11 junction: only after MG-10 passes, the C: folder `media\videos` is removed and replaced by a junction to the D: folder (`New-Item -ItemType Junction`); `(Get-ChildItem C:\KAS-Corpus\Smart-Leiloes\media\videos -Filter *.mp4).Count` is 282 through the junction, C: free space grew by ≥ 195 GB, pytest still passes
- the handoff Evidence section has 4 numbers: files before and after the rename, rows rewritten in kas.db, videos matched (282), and C: free GB before and after

## Must not

- start before the GO, or run while any queue process or `gpu.lock` exists
- touch Note5 (its copy stays as it is) or `C:\KAS-Corpus\learning\_note5-final` contents (move it along with the folder; never delete it)
- delete the C: videos before MG-10's 282/282 hash match, or delete anything else (no `/MIR`, no `/PURGE`)
- write to `D:\Projects\**` outside this repo (D:\Projects\data is GTM's area) or to any other project's folders
- edit `revised/**`, `data/sessions/**`, old log lines or handoff history: they keep the old path as history
- open, print or copy any `secrets` folder or `curseduca.json`
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- `git reset`, `git add -A`, a bare `git commit`, a force push (always `git commit -m "..." -- <paths>`, then `git pull --rebase --autostash` and push)

## Scope

- `kas-rename.ps1` (new, plan 04 prep), DCS4 `D:\KAS-Workename-dryrun\**` (new, scratch)
- `kas/browse.py` (new), `tests/test_browse.py` (new), `docs/USING-KAS.md` (new: a short "Browse a corpus" section only)
- `kas/config.py` (CORPUS_ROOT default), `kas/store_dcs4.py`, `tests/test_store_dcs4.py`, `kas-switchover-note5.ps1`, `kas-switchover-check-dcs4.ps1`, any other `kas/*.py` or `tests/*.py` line that holds the literal old path (path literal only)
- `PLAN.md` (Where things live, steps 6/6b Status; via the `doc-versions` skill), `.claude/run-watch.json` (path strings only)
- DCS4 (not git): `C:\KAS-Corpus\learning` → `C:\KAS-Corpus\Smart-Leiloes` (move), `kas.db` path rewrite, `D:\KAS-Corpus\Smart-Leiloes\**` (new), the C: `media\videos` folder (replace by a junction after MG-10)
- shared: `.planning/handoff/migrate-Maya.md`

## Plans

- 05 corpus browser (MG-12) [size: small], now, ~1.5–2 h; report to the supervisor with the URL, the MG-12 numbers and the commit
- 04 rename + db paths + code (MG-07, MG-08, MG-09) [size: small], then videos to D: (MG-10, MG-11) [size: small, long copy]. Report to the supervisor after MG-09 (the queue may restart from then on) and again at the end.

## Decided before launch

- kas.db holds absolute paths (checked 2026-11-30 23:50: items.local_path 880, items.repo_path 880, items.extra 281, blobs.repo_path 954). Rewrite them with SQL `replace()` in one transaction after `Copy-Item kas.db kas.db.pre-rename`; no junction for the old corpus name.
- The rename is one `Move-Item` on the same volume (instant). Same for the heartbeat files: they live in `~/.claude/state/heartbeat`, outside the corpus.
- Videos: the junction keeps `media\videos` paths valid, so kas.db and code need no change for MG-11.
- The supervisor stops its own log watches before the GO and re-arms them on the new path.

## Open questions

none

## Handoff

`.planning/handoff/migrate-Maya.md` (sections Status with `Now:`, Done, Next, Blockers, Evidence). Update it after each MG item and before any pause; the `Now:` line in plain words for the user.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-11-30 23:52 | Claude (KAS-supervisor-Sofia) | Plan 04: rename learning → Smart-Leiloes (folder, kas.db paths, code) and videos to D: with a junction (PLAN v05 steps 6, 6b). 12-01 00:25: plan 05 read-only corpus browser on 127.0.0.1:7790 (kas.db only), before plan 04; 00:35: mode=ro never immutable, connection per request, no long read transactions; 00:45: Infonova index added (CLAUDE.md v06); 01:00: plan 04 dry-run prep |
| v01 | 2026-11-30 | Claude (KAS-supervisor-Sofia) | Plans 01–03: DCS4 prep, secrets per host, switchover |
