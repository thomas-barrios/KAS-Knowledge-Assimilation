# migrate-Maya brief: prepare DCS4 as the KAS home (code, venv, corpus copy, config check). No switchover yet

Lane: migrate-Maya · supervisor: KAS-supervisor-Sofia · start: e1bb051
Phase budget: 3 pts
Round limit: 2
Model: sonnet. CPU and network only: no GPU, no Ollama, no paid API. The user's words, via owner on 2026-11-30: "lets set DCS4 as our production and have Note5 as interface", then "prep now".

## Goal

DCS4 gets everything KAS needs except the live database: a git clone of the repo, a KAS-only Python venv in which the test suite passes, and a file-for-file copy of the Note5 corpus folders. The config resolves to DCS4's own corpus, where the 282 verified videos already are. Step 5 keeps running on Note5. The switchover (kas.db, queue on DCS4, docs) is a later plan, after step 5's audit (~12-01 04:00).

## Done when

- `ssh dcs4 "git -C D:\Projects\KAS-Knowledge-Assimilation rev-parse HEAD"` prints the same sha as Note5's `git rev-parse HEAD` at the time of the check
- `ssh dcs4 "D:\Projects\KAS-Knowledge-Assimilation\.venv\Scripts\python.exe -m pytest D:\Projects\KAS-Knowledge-Assimilation\tests -q"` exits 0 with the same passed count as `python -m pytest tests -q` on Note5 (both counts written in the handoff)
- `C:\KAS-Corpus\learning\migrate-counts.csv` (on Note5) has one row per folder `raw, lessons, repo, media\audio, media\frames, media\transcripts` plus the file `media\manifest.jsonl`, with `folder,files_note5,bytes_note5,files_dcs4,bytes_dcs4,match`, and `match=True` on 7 of 7 (a snapshot: files the queue writes during the copy may differ; list them in the handoff and recopy them in a second robocopy pass until 7 of 7 match)
- `ssh dcs4 "D:\Projects\KAS-Knowledge-Assimilation\.venv\Scripts\python.exe -c \"import sys; sys.path.insert(0, r'D:\Projects\KAS-Knowledge-Assimilation\kas'); import config; print(config.CORPUS_ROOT, config.DB_PATH)\""` prints `C:\KAS-Corpus\learning C:\KAS-Corpus\learning\kas.db`, and `(Get-ChildItem C:\KAS-Corpus\learning\media\videos -Filter *.mp4).Count` on DCS4 is 282
- `C:\KAS` no longer exists on DCS4 (`Test-Path C:\KAS` is False), removed only after MG-01 passed at D:\Projects
- the handoff has a section `DCS4 data folders` listing what's in `C:\KAS-Corpus` and `D:\KAS-Work` on DCS4 (top-level folders, file counts, GB, who writes each, and whether it is still used). This is a report only: no moves
- `kas-requirements.txt` at the repo root lists the venv's direct dependencies (pinned), and the clone on DCS4 has it

## Must not

- touch the running queue (PID 25152 or its successor), `C:\KAS-Corpus\learning\gpu.lock`, `gpu-queue.*`, any ssh tunnel on ports 11435–11438, or DCS4's Ollama
- copy, open, move or write `kas.db`, `kas.db-wal` or `kas.db-shm` on either machine (robocopy with `/XF kas.db*`), or set `KAS_DB` anywhere
- delete anything on Note5, or delete anything on DCS4 except `C:\KAS\` (only after MG-01 passes at the new path) and the bundle file (no `/MIR`, no `/PURGE`; use `/E`)
- touch GTM's or other projects' folders, venvs, code or processes on DCS4 (anything in `D:\Projects\` except `D:\Projects\KAS-Knowledge-Assimilation\`; `D:\KAS-Work` belongs to the GPU queue; anything outside those, `C:\KAS\` and `C:\KAS-Corpus\`), or install anything system-wide on DCS4 (the venv uses DCS4's own `C:\Users\Wolf\AppData\Local\Programs\Python\Python314\python.exe`)
- copy `C:\KAS-Corpus\secrets\**` anywhere, or print or log any token, cookie or signed URL
- edit any `kas/*.py` or `tests/*.py` file except the `SECRETS` line of `kas/config.py` and the new `tests/test_config.py` (plan 02)
- open, read, print, hash-print or log the contents of any `secrets` folder or `curseduca.json` (`Path.exists()` only)
- commit media, DBs, corpus data or secrets
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- push, deploy, send or share anything (the clone pulls; nothing is pushed)
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- `kas-requirements.txt` (new, repo root)
- `kas/config.py` (the `SECRETS` line only, plan 02) and `tests/test_config.py` (new, plan 02)
- `.gitignore` (add `.venv/` only)
- DCS4 (not git): `D:\Projects\KAS-Knowledge-Assimilation\**` (clone; venv in `.venv`, git-ignored), `C:\KAS\**` (remove only), `C:\KAS-Corpus\learning\{raw,lessons,repo}\**`, `C:\KAS-Corpus\learning\media\{audio,frames,transcripts}\**`, `C:\KAS-Corpus\learning\media\manifest.jsonl` (new files and overwrites only)
- Note5 corpus (not git): `C:\KAS-Corpus\learning\migrate-*.log`, `C:\KAS-Corpus\learning\migrate-counts.csv`
- shared: `.planning/handoff/migrate-Maya.md` (this lane's own file)

## Plans

- 01 prep DCS4: clone + venv + tests, corpus copy + counts, config check [size: small]: MG-01 (clone at Note5 HEAD, pytest same passed count), MG-02 (migrate-counts 7 of 7), MG-03 (config paths + 282 mp4), MG-04 (kas-requirements.txt), MG-05 (C:\KAS removed, data-folder report)

- 02 secrets path per host [size: trivial]: MG-06 (`SECRETS` resolves to `C:\Projects\data\secrets` on Note5 and `D:\Projects\data\secrets` on DCS4; `KAS_SECRETS` overrides; `python -m pytest tests -q` passes on Note5 with 49 + the new tests)

## Decided before launch

- Plan 02 (user's words, 2026-11-30 via owner: "move secret to note5 c:\Projects\data\secrets mirror it in dcs4 D:\Projects\data\secrets"; WAS already moved the file): in config.py, `SECRETS = Path(os.environ["KAS_SECRETS"])` if set, else `D:\Projects\data\secrets` when `socket.gethostname().upper() == "DCS4"`, else `C:\Projects\data\secrets`. tests/test_config.py checks the three cases (env var, DCS4, other host) by monkeypatching `socket.gethostname` and the env, reloading config, and comparing paths only: it never opens the folder. Then `Path.exists()` on `config.SECRETS / "curseduca.json"` prints True on both machines (only True/False, nothing else). After committing, `git pull` (or a bundle) on DCS4 so both are at the same sha. The running queue isn't affected: it loaded config at start, and only curseduca.py uses SECRETS. KAS-supervisor-Sofia updates PLAN.md.

- 2026-11-30 17:40, the user's words via owner: "move it to D:/Project like the others". So the code home on DCS4 is `D:\Projects\KAS-Knowledge-Assimilation` (next to GTM and ROI), with the venv at `.venv` inside it. If C:\KAS already holds a clone, re-clone at the new path (or `git clone C:\KAS\KAS-Knowledge-Assimilation` locally, then set origin to GitHub), carry over any uncommitted file, then recreate the venv. D: has ~66 GB free: code + venv only, no corpus data on D:.

- The switchover (kas.db, queue on DCS4, Note5 query wrapper, docs) is NOT in this run. KAS-supervisor-Sofia adds it as plan 02 after step 5's audit. Stop after plan 01.

- Clone: on DCS4, `git clone https://github.com/thomas-barrios/KAS-Knowledge-Assimilation.git D:\Projects\KAS-Knowledge-Assimilation`. If DCS4 has no GitHub credentials, run `git bundle create` on Note5 into a scratch file, `scp` it to `dcs4:D:\Projects\kas.bundle (delete it after the clone)`, and clone from the bundle with origin set to the GitHub URL. Never paste a token. Later updates use `git pull` or a new bundle.
- Venv: `C:\Users\Wolf\AppData\Local\Programs\Python\Python314\python.exe -m venv D:\Projects\KAS-Knowledge-Assimilation\.venv`, then pip install what `kas/*.py` and `tests/*.py` import outside the stdlib (numpy, requests, pytest; faster_whisper is NOT needed: transcribe and diarize keep using GTM's venv-whisper and venv-diar read-only). If a test needs something more, install it and add it to kas-requirements.txt. If Python 3.14 can't install a package, write it in the handoff Blockers and stop that item.
- Copy: from Note5, `robocopy C:\KAS-Corpus\learning\<folder> \\DCS4\C$\KAS-Corpus\learning\<folder> /E /Z /R:3 /W:10 /NP /XF kas.db* /LOG+:C:\KAS-Corpus\learning\migrate-copy.log`, detached (`Start-Process`) because it may run over 10 min. ssh `dcs4` now uses the 1 Gbps cable. Copy `media\manifest.jsonl` the same way.
- Counts: file count and total bytes per folder, on Note5 with `Get-ChildItem -Recurse -File | Measure-Object Length -Sum`, and the same on DCS4 over ssh. Write migrate-counts.csv. Hashes are not needed here (videos were hashed by store-Dana; these files are small and robocopy checks sizes and times).
- DCS4 already holds `C:\KAS-Corpus\learning\media\videos` (282, verified), Dana's raw lesson.json copies and `C:\KAS-Corpus\code` (Dana's code copy). Leave all three untouched: the copy overwrites lesson.json with the same content, and `C:\KAS-Corpus\code` gets removed at switchover, not now.
- config.py's default `C:\KAS-Corpus\learning` is the same path on DCS4, so no env var and no code change is needed for MG-03.
- Note5's memory is low (≈ 3 GB free). Run robocopy one folder at a time, and don't run pytest on Note5 while robocopy runs.

## Open questions

none

## Handoff

`.planning/handoff/migrate-Maya.md` (format: `~/.claude/templates/handoff.md`; it lives at `C:\Users\Wolf\.claude\templates\handoff.md`, but you don't need to open it: use the sections Status, Done, Next, Blockers, Evidence). Update it at the end of every plan, before any pause, and when the usage watch asks you to save.
