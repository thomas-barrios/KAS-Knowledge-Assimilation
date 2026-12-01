# Handoff: migrate-Maya

## Status

Updated: 2026-12-01 18:10
Now: closed for pace, reopen on sonnet after step 5's audit

**2026-12-01 18:10 closed for pace (user via SPOC: move to sonnet).** Browsers left running (PIDs 12272 :7790, 30804 :7791), since this handoff had no exact restart command. At the plan 04 GO: stop them, regenerate paths.patch (7 hits incl. kas-ollama-restart.ps1), run kas-rename.ps1, then restart: `Start-Process .venv\Scripts\python.exe -ArgumentList 'kas\browse.py','--db','C:\KAS-Corpus\Smart-Leiloes\kas.db','--port','7790'` (and `--db C:\KAS-Corpus\Infonova\_index\infonova-index.db --port 7791`), detached, logs to browse.log / browse-infonova.log in the corpus folder.

**2026-12-01 10:53, Sofia's additions for plan 04:** (1) kas-ollama-restart.ps1 line 5 logs to `C:\KAS-Corpus\learning\gpu-ollama-serve.log`: the regenerated paths.patch must cover it (the -WhatIf grep now shows 7 hits, 6 in the current patch). (2) The rename waits until `gpu.hold` (gpu-Gaia) is gone: kas-rename.ps1 preflight now checks `no-gpu.hold` (stops a real run). -WhatIf 10:51: exit 0, pytest 75 passed, MG-08 PASS on the copy, patch --check OK; queue, browsers and gpu.lock still present.

**Plan 04 prep (dry run) 2026-12-01 00:40, nothing live changed.** Files in D:\KAS-Work\rename-dryrun: migrate-counts-rename-pre.csv (7 rows: _note5-final 3, heartbeat 2, lessons 282, media 23,206 files / 218.6 GB, raw 291, repo 954, root files 63), kas.db (backup-API copy, 0.09 s), mg08.sql, paths.patch (5 lines in config.py, gpu_queue.py, browse.py, check-dcs4.ps1; `git apply --check` OK, not applied), kas-rename-whatif.log. MG-08 on the copy: before items.local_path 880 + items.repo_path 880 (single \), items.extra 281 (JSON \\), blobs.repo_path 954; 0 forward-slash rows; content/embed text 0. 2,995 rows rewritten, 0 left in every form, integrity ok, extra still valid JSON. `kas-rename.ps1 -WhatIf`: exit 0 in 4 s; the preflight shows that the queue (gpu.lock present) and the browsers are still running, which would stop a real run. Open: (a) the Note5-side paths (store_dcs4.NOTE5_CORPUS, test_store_dcs4, kas-switchover-note5.ps1, -Note5Root) name Note5's corpus, which keeps its name, so they are on the allow-list, not patched; (b) the new, not-yet-committed tests/test_kas_cli.py (another lane) has `KAS-Corpus\\learning`: regenerate paths.patch at the GO; (c) PLAN.md is a manual edit via doc-versions after the script. Supervisor-Sofia's answers (2026-12-01 ~00:45): (a) OK, MG-09 = 0 hits outside the Note5 allow-list: `kas/store_dcs4.py` NOTE5_CORPUS, `tests/test_store_dcs4.py`, `kas-switchover-note5.ps1`, the -Note5Root comment in `kas-switchover-check-dcs4.ps1`, plus PLAN.md (edited by hand); (b) kas.py + test_kas_cli.py committed (fe2f0e6). paths.patch regenerated at 00:46: 6 lines incl. test_kas_cli LIVE -> `KAS-Corpus\\Smart-Leiloes` (test_kas_cli 5 passed with it), `git apply --check` OK, reverted; check it again at the GO; (c) OK. At the GO: stop both browser PIDs first; Sofia confirms that the queue has exited.

**Plan 05 (MG-12) 2026-12-01 00:30: corpus browser, commit 0105317.** Running detached: http://127.0.0.1:7790/ (kas.db, PID 12272, log C:\KAS-Corpus\learning\browse.log) and http://127.0.0.1:7791/ (Infonova index, read-only per CLAUDE.md v06, PID 30804, log browse-infonova.log). Search `desocupação` 25 hits, query 0.009 s (page 0.016 s); Infonova `Barbosa` 25 hits, page 0.82 s; item page shows text + local_path (item:535, 12,954 chars). 5-min test (177 requests, 00:26–00:31): kas.db size 37,732,352 and mtime 00:22:40 unchanged; kas.db-wal 107,152 → 131,872 B (the queue's writes; browse.py is query_only). grep insert/update/delete/create/immutable in browse.py = 0. tests/test_browse.py 3 passed (0 open connections after 20 requests); full pytest 63 passed. One full run took 301 s once (not reproduced: 1.67 s after, browse tests 0.56 s). **Stop both PIDs before plan 04's rename** (their logs are in the corpus folder), then restart them on the new path.

Plans 01–03 done (03 PASS with the wal/shm exception, accepted). Plan 04 brief read (b68e98a); waiting for supervisor-Sofia's GO after the step 5 audit.

**Resumed 2026-11-30; switchover check done 19:06.** WAS copied kas.db from DCS4 over \\NOTE5\C$ (the Note5 script was not used). `kas-switchover-check-dcs4.ps1` exit 1: hash PASS (091C05A5…60EF, 24,596,480 bytes, = Note5), integrity ok, pytest 57 passed, counts 7/7. FAIL no-wal-shm: kas.db-wal (0 B) and -shm (32 KB) created 19:04:17–19:04:54 by another opener (not this lane), kas.db unchanged (hash equal). Left in place and reported to supervisor-Sofia. The check script now also takes -Note5Hash / -Note5Root and checks both wal and shm. One fixture run hung after the integrity step and was killed; cause unknown, and the real run finished in under a minute.

**Stopped by user 2026-11-30** (order relayed by was-wolf-ai-setup-fd: stop all work). Nothing of this lane is running: the background wait for `migrate-final.log` was stopped. State at stop: scripts at cdf24bc accepted by supervisor-Sofia; Note5 script not run yet (user runs it after the Note5 queue ends); C:\KAS removal is the user's own (off this lane's list). Resume: when `C:\KAS-Corpus\learning\migrate-final.log` on DCS4 shows DONE, run `pwsh -File D:\Projects\KAS-Knowledge-Assimilation\kas-switchover-check-dcs4.ps1` and send the result to supervisor-Sofia.

Plan 01 done 2026-11-30 except MG-05's old-clone removal on DCS4 (blocked by the local guard, needs the user). Brief at fe089a9 (code home D:\Projects). Stopped: the switchover is plan 02.

Plan 02 (MG-06) done 2026-11-30 at 52c9179: `SECRETS` = `KAS_SECRETS` if set, else `D:\Projects\data\secrets` on host DCS4, else `C:\Projects\data\secrets` (one line in kas/config.py, socket imported inline to keep the edit to that line). New `tests/test_config.py` (3 tests, paths only). Note5 pytest 52 passed (49 + 3), exit 0; DCS4 50 passed + the same 2 kas.db tests. `(SECRETS / "curseduca.json").exists()`: Note5 True, DCS4 True. DCS4 fast-forwarded by bundle (deleted after).

2026-11-30 18:00 (supervisor-Sofia GO: Note5 retired, switchover before the step 5 audit): `kas-switchover-note5.ps1` + `kas-switchover-check-dcs4.ps1` at cdf24bc. Dry run on a scratch fixture on DCS4 (share and -Usb modes): ALL PASS. Nothing run on Note5, queue not started. DCS4 pytest is now 57 (fixture schema, no kas.db needed). User runs on Note5: `powershell -ExecutionPolicy Bypass -File C:\Projects\KAS-Knowledge-Assimilation\kas-switchover-note5.ps1` (after `git pull`, or from a USB copy; `-Usb E:` if the share is down), then on DCS4 `pwsh -File D:\Projects\KAS-Knowledge-Assimilation\kas-switchover-check-dcs4.ps1`.

## Done

- MG-01 PASS with exception: 2 tests need kas.db, rerun at switchover. Note5 49 passed (exit 0); DCS4 47 passed + 2 failed (`test_gpu_queue.py::test_reembed_facts_changed_fact_gets_new_row`, `::test_verify_stage_after_describe_reembeds_changed`; both read the schema from the live kas.db at tests/test_gpu_queue.py:194, and DCS4 has no kas.db by design). Accepted by KAS-supervisor-Sofia; Gaia switches the test to a fixture schema after step 5.
- MG-01 clone: DCS4 has no GitHub credentials, so `D:\Projects\KAS-Knowledge-Assimilation` was cloned from a `git bundle` of Note5 `main` (origin set to the GitHub URL, bundle deleted) and fast-forwarded the same way; sha check in Evidence. Since 2026-11-30 main is pushed (commit-and-push rule): DCS4 now updates with `git pull --ff-only origin main` from GitHub (tested: c2ccfd4, tracking origin/main); bundles are no longer needed.
- Venv: `D:\Projects\KAS-Knowledge-Assimilation\.venv` from DCS4's Python 3.14, `pip install -r kas-requirements.txt` (all wheels fine on 3.14). `.gitignore` already had `.venv/` (line 49): no change.
- MG-02: robocopy one folder at a time (detached, log `C:\KAS-Corpus\learning\migrate-copy.log`, all exit 1 = copied with no failures, `/XF kas.db*`, `/E` only). `C:\KAS-Corpus\learning\migrate-counts.csv`: 7 of 7 match on the first pass, no recopy needed.
- MG-03: config prints `C:\KAS-Corpus\learning C:\KAS-Corpus\learning\kas.db`; DCS4 `media\videos` has 282 `*.mp4`.
- MG-04: `kas-requirements.txt` (numpy 2.5.4, requests 2.34.2, PyYAML 6.0.3, pytest 9.2.0), commit 439df30, present in the DCS4 clone.
- MG-05 report: `DCS4 data folders` below.

## Next

Plan 04 (brief v02, b68e98a), only on supervisor-Sofia's GO after the step 5 audit:
1. Start checks: no gpu_queue/describe_course/verify_facts/embed process, no gpu.lock, kas.db not open (rename to itself).
2. MG-07: counts before, `Move-Item` learning → Smart-Leiloes, counts after → migrate-counts-rename.csv.
3. MG-08: `kas.db.pre-rename` backup, then one transaction of `replace()` on items.local_path/repo_path/extra and blobs.repo_path (recount first; check the JSON-escaped form in items.extra); 0 old rows left, integrity ok, 100 sampled paths exist.
4. MG-09: old path out of kas/, tests/, *.ps1, PLAN.md (doc-versions), CLAUDE.md, .claude/*.json; pytest same count, `gpu_queue.py --status` same numbers, `check_corpus.py counts --strict` exit 0. Report to the supervisor (the queue may restart).
5. MG-10: D: free ≥ 230 GB (407 GB free at 2026-11-30 23:53), robocopy videos to D:\KAS-Corpus\Smart-Leiloes\media\videos detached, 282/282 SHA-256 = store-verify.csv → videos-verify-d.csv.
Answers from supervisor-Sofia (2026-11-30 23:58): (1) count every path form in kas.db (single \, \\, /), rewrite each to the same form, 0 left per form; (2) do NOT edit CLAUDE.md (no old path there; edits need the user's own word), only report a hit; (3) sample 100 local_path right after MG-08 and again after MG-11.
6. MG-11: replace C: media\videos by a junction to D:, 282 mp4 through it, C: free +≥ 195 GB, pytest passes. Evidence: 4 numbers. Report to the supervisor.

## Blockers

- (resolved 2026-11-30) MG-05 old-clone removal: the user deleted C:\KAS.
- Note5 has no pytest installed (tests say "No pytest on Note5"); the Note5 count came from a throwaway venv in the session scratchpad with kas-requirements.txt. Those tests open Note5's kas.db read-only (schema only), as they always do.

## Switchover checklist (plan 03)

Start only when step 5's END.json is green. DCS4 can't reach Note5 (no share or ssh that way), so **Note5 pushes** kas.db and the final sync. All the Note5 steps (1–4) go in one script, `kas-switchover-note5.ps1` (to write in plan 03; it never deletes on Note5, uses `/E` and never `/MIR`). The user or the Note5 bridge runs it once on Note5 and it logs to `C:\KAS-Corpus\learning\migrate-final.log`. Steps 5–9 run on DCS4.

| # | Where | Step | Check |
| --- | --- | --- | --- |
| 1 | Note5 | Queue has exited (create `gpu-queue.STOP`, or it ends by itself after step 5) | No python process runs `gpu_queue.py`; `gpu.lock` is free; no ssh tunnel on 11435–11438; `kas.db-wal` is gone or 0 bytes after a `PRAGMA wal_checkpoint(TRUNCATE)` |
| 2 | Note5 → DCS4 | Copy `kas.db` (after the checkpoint, nothing has it open) to `\\DCS4\C$\KAS-Corpus\learning\kas.db` with robocopy `/Z`, no `-wal`/`-shm` | On DCS4, `PRAGMA integrity_check` returns `ok` (`.venv` python, sqlite3) |
| 3 | Note5 → DCS4 | Final robocopy of `raw, lessons, repo, media\audio, media\frames, media\transcripts` + `media\manifest.jsonl` (`/E /Z /XF kas.db*`, one folder at a time), then rewrite `migrate-counts.csv` | 7 of 7 `match=True` |
| 4 | both | Hash check on kas.db: `Get-FileHash -Algorithm SHA256` on Note5 and over ssh on DCS4 | The two hashes are equal (record both in the log and the handoff) |
| 5 | DCS4 | `git pull --ff-only origin main`, then `.venv\Scripts\python.exe -m pytest tests -q` | All tests pass, including `test_gpu_queue.py::test_reembed_facts_changed_fact_gets_new_row` and `::test_verify_stage_after_describe_reembeds_changed`; count = Note5's (52 at 726bf36) |
| 6 | DCS4 | The queue runs on DCS4 with Ollama on localhost. **This needs a code change first:** `gpu_queue.py` opens an ssh tunnel to dcs4 (`OLLAMA_PORT` 11436, line ~379), `verify_facts.py` uses port 11438, and transcribe/diarize go through `ssh dcs4` and the `\\DCS4\D$\KAS-Work` share (`lessons.py:119-121`, `gpu_queue.py:218-272`). Add a local mode when the hostname is DCS4 (`OLLAMA_HOST=http://127.0.0.1:11434`, no tunnel, local subprocess, local work folder), plus tests | `gpu_queue.py --status` on DCS4 reads the copied kas.db; one small batch runs end to end with no ssh child process and Ollama `/api/ps` on 127.0.0.1:11434 |
| 7 | Note5 | Query wrapper: a small `kas-query.ps1` (or `.py`) on Note5 that runs the query CLI on DCS4 over `ssh dcs4` with DCS4's `.venv` and the repo there | One sample query from Note5 returns the same rows as running it on DCS4 directly |
| 8 | repo | Docs: PLAN.md (DCS4 = production, Note5 = interface; step status), project `CLAUDE.md` (paths, `gpu.lock` now on DCS4, long runs on DCS4), `.claude/run-watch.json` guards if paths moved; doc-versions archive first | Committed and pushed; DCS4 pulls the same sha |
| 9 | user | Cleanup decisions (the user decides; nothing is deleted by a lane without a yes): `D:\KAS-Work` (~3 GB, redundant once the queue is local), `C:\KAS-Corpus\code` (Dana's code copy), DCS4 `C:\KAS` (old first clone, the guard blocked its removal), and later Note5's corpus copy and kas.db (keep as a backup until DCS4 has run cleanly for a while) | Each item marked keep / delete in the handoff with the user's words. 2026-11-30: `C:\KAS-Corpus\code` **delete** (user: "delete", done by the user; gone, checked by this lane); DCS4 `C:\KAS` **delete** (user deleted it; `Test-Path` False). Still open: `D:\KAS-Work`, Note5's corpus copy and kas.db |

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
