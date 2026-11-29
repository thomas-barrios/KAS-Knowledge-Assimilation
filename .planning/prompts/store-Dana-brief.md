# store-Dana brief: move KAS videos to DCS4 (verified, then delete the Note5 copies) and run the remaining media on DCS4's CPU

Lane: store-Dana · supervisor: KAS-supervisor-Sofia · start: 1c4d24a
Phase budget: 4 pts
Round limit: 2
Model: sonnet. CPU and network only: no GPU, no paid API. The user's words, via owner on 2026-11-29: "move the finished videos to DCS4", then "centralize storage into DCS4 if possible, delete from Note5 to save space".

## Goal

All 282 lesson videos live on DCS4 in a KAS-only folder, `C:\KAS-Corpus\learning\media\videos` (DCS4 C: has 350 GB free; D: has only 66 GB). Note5 keeps a directory symlink at `C:\KAS-Corpus\learning\media\videos` → `\\DCS4\C$\KAS-Corpus\learning\media\videos`, so every script and lane keeps working with no code change. About 190 GB is freed on Note5. The lessons Mila hasn't done yet get their audio and keyframes made on DCS4's CPU (Ryzen 7 9800X3D, 16 threads) instead of the laptop. kas.db, raw, and the small derived media stay on Note5.

## Done when

- `C:\KAS-Corpus\learning\store-verify.csv` has 282 rows (one per video named in a `lesson.json` `file` field), each with `name,size_note5,size_dcs4,sha_note5,sha_dcs4,match`, and `match=True` on 282 of 282 (SHA-256 by `Get-FileHash`; use the manifest `sha256` for Note5 where a row has it)
- `C:\KAS-Corpus\learning\store-deletes.log` has 1 line per deleted Note5 video (time, name, size, sha), and every deleted name is `match=True` in store-verify.csv. 0 deletes of anything else
- `(Get-Item C:\KAS-Corpus\learning\media\videos).LinkType` is `SymbolicLink`, its target is the DCS4 folder, and `python kas/check_corpus.py counts` still prints mp4 = 282 (TOTAL)
- `media\manifest.jsonl` has ok/dup rows for 282 of 282 video lessons (no lesson id twice), and each new row's audio exists in Note5 `media\audio` and its frames in `media\frames`
- C: free on Note5 is ≥ 250 GB at the end (`Get-PSDrive C`)

## Must not

- delete any Note5 file that isn't a video with `match=True` in store-verify.csv, or delete anything on DCS4
- delete or move a video while a process has it open: Mila's media loop (PID 18184) must be stopped first, and no `lessons.py media` may run on Note5 during the cutover
- touch GTM's folders on DCS4 (`D:\Projects\**`, `D:\KAS-Work` belongs to the GPU lanes, anything outside `C:\KAS-Corpus`), or GTM's processes. Use GTM's Python only read-only, as an interpreter
- move `kas.db`, `raw\`, `repo\`, `lessons\`, `media\audio`, `media\frames` or `media\transcripts` (those stay on Note5 in this run)
- edit any `kas/*.py` file except the new `kas/store_dcs4.py`
- append to `media\manifest.jsonl` while Mila's loop runs (it's her file until she stops; then it's yours)
- use the GPU or a paid API, or print or log `C:\KAS-Corpus\secrets\*`
- commit media, DBs, corpus data or secrets
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- push, deploy, send or share anything
- `git reset`, `git add -A`, or a bare `git commit` (always `git commit -m "..." -- <paths>`)

## Scope

- `kas/store_dcs4.py` (new: copy + verify, remote media run, unpack + manifest merge, cutover)
- `tests/test_store_dcs4.py` (new)
- Note5 corpus (not git): `C:\KAS-Corpus\learning\media\videos` (copy from it, then delete verified files, then replace it with the symlink), `media\audio\**` and `media\frames\**` (new files only), `media\manifest.jsonl` (append only, after Mila stops), `C:\KAS-Corpus\learning\store-*.log`, `store-verify.csv`
- DCS4 (not git): `C:\KAS-Corpus\**` (KAS-only: videos, a copy of raw lesson.json for the remote media run, its own media work folder, and the KAS code copy in `C:\KAS-Corpus\code`)
- shared: `.planning/handoff/store-Dana.md` (this lane's own file)

## Plans

- 01 copy + verify + remote media for turma38 [size: small]: ST-01 (store-verify 282 of 282), ST-02 (turma38 media made on DCS4, merged into the manifest; bonus and outros went back to media-Mila at 15:25 because this lane stalled)
- 02 cutover: stop Mila, finish media, delete verified Note5 videos, create the symlink [size: small]: ST-03 (symlink + counts mp4 282), ST-04 (Note5 C: ≥ 250 GB, manifest 282 of 282)

## Decided before launch

- Copy: `robocopy C:\KAS-Corpus\learning\media\videos \\DCS4\C$\KAS-Corpus\learning\media\videos /E /Z /R:3 /W:10 /NP /LOG+:C:\KAS-Corpus\learning\store-copy.log`, detached (`Start-Process`). It's 1 Gbps Ethernet: 190 GB takes about 30–40 min. Hash on DCS4 locally with `ssh dcs4` + `Get-FileHash`. Note5 hashes come from the manifest where present; hash the rest on Note5.
- Remote media: copy `kas/*.py` to DCS4 `C:\KAS-Corpus\code`, and copy the needed `raw\curseduca\<slug>\**\lesson.json` to DCS4 `C:\KAS-Corpus\learning\raw\...`. Then run `lessons.py media --slug <s>` there for `imersao-turma38-mentoriadza`, `modulos-bonus-mentoria-dza` and `outros-conteudos-mentoria-dza-1746633599692`, with `KAS_CORPUS=C:\KAS-Corpus\learning` and `KAS_DB` pointing at a scratch path on DCS4 (media doesn't use the DB), DCS4 ffmpeg (WinGet), and GTM's `D:\Projects\data\venv-whisper\Scripts\python.exe` read-only. Up to 3 slugs run in parallel on DCS4, each with its own manifest file (`manifest-<slug>.jsonl`): run the 3 slugs as 3 processes with `KAS_CORPUS` set to 3 separate work roots that share the videos folder by path, or run them sequentially if that's simpler. Measure, and pick what finishes first.
- Unpack: copy the new `media\audio\*` and `media\frames\**` back to Note5. Rewrite each row's `lesson.json` path (`lesson.json` field and `member`) to the Note5 path. Append the rows to the Note5 manifest only after Mila has stopped, skipping any lesson id already present.
- Mila keeps `imersao-turma39-mentoriadza` (in progress) on Note5. KAS-supervisor-Sofia tells her to stop her loop after turma39 and not start turma38, bonus or outros. Her stop is the cutover signal: you then own the manifest.
- Cutover order, after ST-01 is 282 of 282 and Mila has stopped: (1) delete the verified Note5 files one by one, logging each; (2) remove the now-empty folder; (3) `cmd /c mklink /D C:\KAS-Corpus\learning\media\videos \\DCS4\C$\KAS-Corpus\learning\media\videos` (this session is admin, and local-to-remote symlinks are enabled); (4) run `check_corpus.py counts`, which must show mp4 282. If any step fails, stop and write it in the handoff Blockers. Delete nothing more.
- PLAN.md's "Where things live" is updated by KAS-supervisor-Sofia (doc-versions), not by you. config.py stays unchanged (the symlink keeps the paths).
- gpu-Gaia transcribes from `media\audio` on Note5 and never reads videos, so she's unaffected.

## Open questions

none

## Handoff

`.planning/handoff/store-Dana.md` (format: `~/.claude/templates/handoff.md`). Update it at the end of every plan, before any pause, and when the usage watch asks you to save.
