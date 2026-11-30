# Handoff: migrate-Maya

## Status

Plan 01 done 2026-11-30 except MG-05's old-clone removal on DCS4 (blocked by the local guard, needs the user). Brief at fe089a9 (code home D:\Projects). Stopped: the switchover is plan 02.

Plan 02 (MG-06) done 2026-11-30 at 52c9179: `SECRETS` = `KAS_SECRETS` if set, else `D:\Projects\data\secrets` on host DCS4, else `C:\Projects\data\secrets` (one line in kas/config.py, socket imported inline to keep the edit to that line). New `tests/test_config.py` (3 tests, paths only). Note5 pytest 52 passed (49 + 3), exit 0; DCS4 50 passed + the same 2 kas.db tests. `(SECRETS / "curseduca.json").exists()`: Note5 True, DCS4 True. DCS4 fast-forwarded by bundle (deleted after).

## Done

- MG-01 PASS with exception: 2 tests need kas.db, rerun at switchover. Note5 49 passed (exit 0); DCS4 47 passed + 2 failed (`test_gpu_queue.py::test_reembed_facts_changed_fact_gets_new_row`, `::test_verify_stage_after_describe_reembeds_changed`; both read the schema from the live kas.db at tests/test_gpu_queue.py:194, and DCS4 has no kas.db by design). Accepted by KAS-supervisor-Sofia; Gaia switches the test to a fixture schema after step 5.
- MG-01 clone: DCS4 has no GitHub credentials, so `D:\Projects\KAS-Knowledge-Assimilation` was cloned from a `git bundle` of Note5 `main` (origin set to the GitHub URL, bundle deleted) and fast-forwarded the same way; sha check in Evidence. Since 2026-11-30 main is pushed (commit-and-push rule): DCS4 now updates with `git pull --ff-only origin main` from GitHub (tested: c2ccfd4, tracking origin/main); bundles are no longer needed.
- Venv: `D:\Projects\KAS-Knowledge-Assimilation\.venv` from DCS4's Python 3.14, `pip install -r kas-requirements.txt` (all wheels fine on 3.14). `.gitignore` already had `.venv/` (line 49): no change.
- MG-02: robocopy one folder at a time (detached, log `C:\KAS-Corpus\learning\migrate-copy.log`, all exit 1 = copied with no failures, `/XF kas.db*`, `/E` only). `C:\KAS-Corpus\learning\migrate-counts.csv`: 7 of 7 match on the first pass, no recopy needed.
- MG-03: config prints `C:\KAS-Corpus\learning C:\KAS-Corpus\learning\kas.db`; DCS4 `media\videos` has 282 `*.mp4`.
- MG-04: `kas-requirements.txt` (numpy 2.5.4, requests 2.34.2, PyYAML 6.0.3, pytest 9.2.0), commit 439df30, present in the DCS4 clone.
- MG-05 report: `DCS4 data folders` below.

## Next

- User: remove the old first clone + venv at DCS4 `C:\KAS` (clean, nothing to carry over), e.g. `ssh dcs4` then Remove-Item on it, recursive. Then `Test-Path C:\KAS` is False and MG-05 is done.
- Plan 02 (switchover, supervisor): rerun DCS4 pytest once kas.db is there (expect 49).

## Blockers

- MG-05 old-clone removal: the local guard refuses it ("Remove-Item on system path ... is blocked"); the user runs it or allows it.
- Note5 has no pytest installed (tests say "No pytest on Note5"); the Note5 count came from a throwaway venv in the session scratchpad with kas-requirements.txt. Those tests open Note5's kas.db read-only (schema only), as they always do.

## DCS4 data folders

Snapshot 2026-11-30 ~17:50, read-only (no moves). GB = GiB.

| Folder | Files | GB | Last write | Who writes | Still used? |
| --- | --- | --- | --- | --- | --- |
| `C:\KAS-Corpus\code\` | 22 | 0.00 | 11-30 00:11 | store-Dana (copy of `kas/*.py` for store_dcs4) | No; brief: remove at switchover |
| `C:\KAS-Corpus\scratch\` | 0 | 0 | – | none seen | No (empty) |
| `C:\KAS-Corpus\learning\media\videos\` | 282 | 199.68 | 11-29 12:37 | store-Dana (store_dcs4, hashed) | Yes: the master video store |
| `C:\KAS-Corpus\learning\media\{audio,frames,transcripts}\` + `manifest.jsonl` | 281 / growing / 599 | 2.87 / growing / 0.10 | 11-30 (copy running) | this lane's robocopy from Note5 (earlier: store-Dana) | Yes: future production corpus |
| `C:\KAS-Corpus\learning\media\tmp\` | 0 | 0 | – | media step temp | Empty |
| `C:\KAS-Corpus\learning\{raw,lessons,repo}\` | 291 / 282 / 954 | 0.00 / 0.01 / 3.01 | 11-30 15:44 | this lane's robocopy (raw: store-Dana) | Yes: future production corpus |
| `C:\KAS-Corpus\learning\store-*.csv/.log` | 3 files | <0.01 | 11-30 00:37 | store-Dana | Evidence only |
| `D:\KAS-Work\code\` | 4 (`config.py`, `transcribe.py`, `diarize.py`, `__pycache__`) | 0.00 | 11-29 10:39 | Note5's `lessons.py` / `gpu_queue.py` push code via `\\DCS4\D$\KAS-Work\code` | Yes: GPU queue runs transcribe/diarize from here (GTM venvs) |
| `D:\KAS-Work\learning\audio\` | 281 | 2.87 | 11-30 | Note5 GPU queue (staged audio for transcribe) | Yes while the queue runs on Note5; duplicates `C:\KAS-Corpus\learning\media\audio` |
| `D:\KAS-Work\learning\transcripts\` | 599 | 0.10 | 11-30 15:44 | transcribe.py / diarize.py on DCS4, pulled back by the queue | Yes, same; duplicates media\transcripts |
| `D:\KAS-Work\learning\{transcribe.log, diarize.log, manifest.jsonl}` | 3 | <0.01 | 11-30 15:44 | same | Yes (logs) |

After switchover (queue on DCS4, corpus at `C:\KAS-Corpus\learning`), `D:\KAS-Work` and `C:\KAS-Corpus\code` look redundant (~3 GB): a decision for plan 02, not this run.

## Evidence

- `migrate-counts.csv`: raw 291/587355, lessons 282/13836482, repo 954/3231361751, media\audio 281/3078506084, media\frames 22043/985680196, media\transcripts 599/111230787, media\manifest.jsonl 1/224514; Note5 = DCS4, match=True 7 of 7.
- Note5 `python -m pytest tests -q` (scratchpad venv) → `49 passed in 0.94s`, exit 0.

- `ssh dcs4 "D:\Projects\KAS-Knowledge-Assimilation\.venv\Scripts\python.exe -m pytest D:\Projects\KAS-Knowledge-Assimilation\tests -q"` → `2 failed, 47 passed in 0.82s`, `sqlite3.OperationalError: unable to open database file` at tests/test_gpu_queue.py:194 (same at the old C:\KAS path: 47 + 2).
