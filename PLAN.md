# KAS — plan (KISS)

2026-11-28 · replaces `_OLD_KAS-Knowledge-Assimilation` (276 KB of planning, 0 lines of code)

## Goal

SmartLeilões (Smart Academy) course → searchable, labeled, citable corpus on Note5 (`C:\KAS-Corpus\learning`), built from copied GTM tooling.

## What went wrong last time

*   Full GSD ceremony (research ×6, PROJECT, REQUIREMENTS with 43 items, 7–9 phase roadmap, revised roadmap) for a copy-and-adapt job.
*   Designed for later needs up front: remote GPU queue, connector contract, multi-machine config layering, GTM migration, APEX.
*   Rule now: **no planning docs beyond this file; no feature until the corpus needs it.**

## Steps

| # | Step | Done when | Status |
| --- | --- | --- | --- |
| 1 | **Copy.** Code in `C:\Projects\KAS-Knowledge-Assimilation` (git) on Note5. Copy from GTM, unchanged except paths: `assimilate.py`, `repo.py`, `takeout_audio.py` (audio + keyframes), `transcribe.py`, `diarize.py`, `register.py`, `frames_repo.py`, `describe.py`, `embed.py`. One `config.py` holds `CORPUS_ROOT` (`C:\KAS-Corpus\learning` on Note5) and the DB path. | Scripts run against an empty `learning` DB with GTM's schema | done 2026-11-29 5a27085 |
| 2 | **Fetch.** One new script `curseduca.py`: read token from a file (copied once from the logged-in browser), list the courses page, per lesson get watch + video metadata, download MP4, save `lesson.json`. 1–2 requests at a time, stop on 401. | Module 01 (6 lessons) downloaded with metadata | done 2026-11-29 42fbeb2 |
| 3 | **Process Module 01.** audio → keyframes → transcribe (large-v3, auto language) → register → `lesson.md` (transcript with frames at timestamps). | FTS search finds a known phrase with `@mm:ss` | done 2026-11-29 264cce8 |
| 4 | **Label + embed.** Copy of `describe.py` with a `course-auction` prompt (concepts, legal refs, procedures, checklists, figures, risks, examples; each fact `{text, lesson, t}`); run `embed.py`. | Query "desocupação" returns cited facts | done 2026-11-30 9cc79ff |
| 5 | **Full course.** Detached run with a log: all modules shown on the courses page, then immersions (diarized), then bonus. | Lesson counts match the courses page; spot-check 10 citations | done 2026-12-01 f34c407 |
| 6 | **Rename corpus.** `C:\KAS-Corpus\learning` → `C:\KAS-Corpus\Smart-Leiloes` (user, 2026-11-30), right after step 5's audit: queue stopped, folder moved, paths in `kas/config.py`, `kas/store_dcs4.py`, tests, scripts and docs switched. | Old path in 0 code/test/doc files (grep); pytest all pass; `gpu_queue.py --status` and `check_corpus.py counts --strict` give the same numbers as before the move | done 2026-12-01 51f3c52 |
| 6b | **Videos to D:.** With or right after step 6 (user, 2026-11-30): robocopy `C:\KAS-Corpus\Smart-Leiloes\media\videos` (282 mp4, 199.7 GB) to the KAS-owned `D:\KAS-Corpus\Smart-Leiloes\media\videos` (never `D:\Projects\data`, GTM's area), then replace the C: folder with a junction to D:, so paths in `kas.db` and the code stay valid with no DB change. Since 2026-12-10 the D: folder is `D:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes\media\videos` (moved under the company folder; junction repointed, 282 mp4). D: free space checked right before (needs ≥ 230 GB; 397 GB on 11-30). The C: copy is deleted only after the check passes; Note5 keeps its own copy. | 282 of 282 mp4 on D: with size and SHA-256 equal to `store-verify.csv`; every video path in `kas.db` resolves through the junction (282/282 `Test-Path`); pytest all pass; C: free space grows by ≥ 195 GB | done 2026-12-01 51f3c52 |
| 6c | **Merge onto C:, company folder.** (user, 2026-12-10) Videos back from D: to C: (SHA-256 282/282 vs `store-verify.csv`, junction removed, D: copy deleted); then Smart-Leiloes and SmartApp moved to `C:\KAS-Corpus\ROI-Investments\` with `kas/move_corpus.py` (kas.db backed up, 2995 + 218 stored paths rewritten; the folder was first named ROI-Investimentos and renamed the same day the same way). `kas.py --project` finds `<root>\<P>` or `<root>\<company>\<P>`; `--company` picks one. Infonova and MFW stay at `C:\KAS-Corpus\<P>`. | 0 stored paths name an old prefix; 1760/1760 and 218/218 stored files exist; pytest 80; `counts --strict` 282/282 | done 2026-12-10 3f45998 |
| 7 | **Corpus per project (self-serve).** Any project (GTM first, then ROI, …) builds and updates its own corpus with KAS tooling, by itself (user, 2026-11-30). KAS code stays in this repo and is called, never copied. One entry `kas.py --project <P> <cmd>` (`init`, `import`, `assimilate`, `media`, `describe`, `embed`, `query`, `status`); corpus at `C:\KAS-Corpus\<P>` (`KAS_CORPUS`), one `kas.db` per project, never shared. Import adapters only for what the first users need: a folder of files and e-mail (`.eml`/`.mbox`); audio/video through the existing media steps. Describe prompt per project (a prompt file in the project's corpus folder). GPU stages through the shared queue (`gpu.lock`, one heavy job at a time, KAS-first rule while CLAUDE.md says so). How-to `docs/USING-KAS.md` for another project's session. | (a) Smart-Leiloes unchanged: pytest all pass, `counts --strict` and `query --check` exit 0 after the refactor. (b) A GTM session, from the how-to alone, builds `C:\KAS-Corpus\GTM-test` from ≥ 20 files incl. ≥ 5 e-mails and ≥ 1 audio or video: 100 % registered, 0 duplicates after SHA-256 dedup, ≥ 95 % described, 100 % embedded, one query returns ≥ 3 cited hits. (c) Re-running `import` + `assimilate` with 5 new files processes exactly those 5. (d) `gpu.lock` log shows no overlap between two projects' GPU jobs | todo |

Access for CIM: plain CLI query script first; MCP only when CIM actually calls it.

## Rules (from GTM, keep)

*   Never edit GTM code or touch its runs; copy only. GTM's venvs, Ollama and models are read-only. DCS4's 4090 is shared with GTM since 2026-11-30 20:55 (CLAUDE.md v04): KAS step 5 goes first, start/end announced owner to owner, one heavy job at a time through `gpu.lock`.
*   Whisper large-v3, never turbo; never force language.
*   Dedup by SHA-256 before labeling.
*   Only take courses the user's courses page shows; never log tokens; never ask for a password.
*   Paid API jobs: estimate + cap + user approval first.

## Later (only when asked)

Connector contract beyond step 7's adapters, multi-machine config, GTM `infonova` migration, APEX. (Generalized core and the shared GPU queue moved into step 7.)

## Where things live

Since 2026-11-30 (user: "set DCS4 as our production and have Note5 as interface"), DCS4 is the KAS home and Note5 is the interface. Switchover done 2026-11-30 19:06 (kas.db copied from Note5, hash-checked); step 5 runs on DCS4 since 19:07. Note5 is retired from the run.

*   Code: DCS4 `D:\Projects\KAS-Knowledge-Assimilation` (git clone, KAS-only venv in `.venv`, deps in `kas-requirements.txt`), next to the other projects. Development stays on Note5 `C:\Projects\KAS-Knowledge-Assimilation`; DCS4 gets updates by `git pull`.
*   Corpus: DCS4 `C:\KAS-Corpus\<corpus>\` or `C:\KAS-Corpus\<company>\<corpus>\` (Smart-Leiloes and SmartApp under `ROI-Investments`; all on C:, no junctions since 2026-12-10) (`kas.db`, `raw\`, `media\` audio/frames/transcripts/videos, `lessons\`, `repo\`). It stays on C: because D: has 63 GB free and the corpus is about 210 GB (user's choice "a", 2026-11-30). `config.py`'s default path is the same on both machines, so the corpus needs no config change. `kas.db` lives on DCS4's local disk only: SQLite on a network share isn't safe, so Note5 never opens it directly.
*   Videos: 282 files, 199.7 GB, on DCS4 `C:\KAS-Corpus\ROI-Investments\Smart-Leiloes\media\videos` (size + SHA-256 verified 282 of 282 in `store-verify.csv`).
*   Note5 copy: Note5 `C:\KAS-Corpus` (including the videos) stays as it is until the user decides; nothing there is deleted. At the switchover, a final sync plus a count/hash check brings DCS4 up to date.
*   GPU and CPU stages (media, transcribe, diarize, describe, check, embed): run on DCS4 with `gpu.lock`. Transcribe and diarize use GTM's venv-whisper and venv-diar read-only; Ollama is local. Until the switchover, the queue runs from Note5 over ssh tunnels.
*   Secrets: `curseduca.json` lives at Note5 `C:\Projects\data\secrets` and is mirrored at DCS4 `D:\Projects\data\secrets` (user, 2026-11-30). `config.SECRETS` picks the folder by host, and `KAS_SECRETS` overrides it. Only the fetch reads it; it is never printed or logged.
*   Interface (Note5): the query CLI runs on DCS4 over ssh. The fetch stays on Note5, because the Curseduca token is there, and new downloads are copied to DCS4.

## Open decisions

None.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v10 | 2026-12-10 16:27 | Claude (on the user's words "c" and "go a") | Step 6c: corpus merged onto C: (videos back from D:), Smart-Leiloes and SmartApp under C:\KAS-Corpus\ROI-Investimentos; kas.py finds flat or company layout; 16:30 company folder renamed ROI-Investments |
| v09 | 2026-12-10 15:24 | Claude (on the user's word "a") | Step 6b: videos now live under D:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes; C: junction repointed |
| v08 | 2026-12-01 17:30 | Claude (KAS-lead-Lia) | Step 6b done: 282 mp4 (199.68 GB) on D: (SHA-256 282/282 vs store-verify.csv), C: media/videos is a junction to D:, C: copy deleted (+200 GB free) |
| v07 | 2026-12-01 17:08 | Claude (KAS-lead-Lia) | Step 6 done: corpus is C:\KAS-Corpus\Smart-Leiloes (counts --strict 282/282, pytest 79, 0 old paths outside the Note5 allow-list) |
| v06 | 2026-12-01 16:48 | Claude (KAS-lead-Lia) | Step 5 done (tester audit: counts --strict 282/282, 10 citations supported); step 6 doing |
| v05 | 2026-11-30 21:34 | Claude (KAS-supervisor-Sofia, on the user's words via owner-Anny) | Steps 6 (rename learning → Smart-Leiloes after the step 5 audit) and 7 (corpus per project, self-serve KAS tooling for other projects, Done when in numbers); GPU rule shared with GTM (CLAUDE.md v04); switchover done; Later list trimmed. 21:55: step 6b (videos C: → D:, junction, hash check before deleting the C: copy) |
| v04 | 2026-11-30 17:00 | Claude (KAS-supervisor-Sofia, on the user's word) | Where things live: DCS4 is the KAS home (code D:\Projects\KAS-Knowledge-Assimilation, corpus C:\KAS-Corpus, choice "a"), Note5 is the interface and keeps its copy; switchover after step 5. Secrets: Note5 C:\Projects\data\secrets, mirrored at DCS4 D:\Projects\data\secrets, chosen per host (52c9179) |
| v03 | 2026-11-30 14:53 | Claude (KAS-owner-Anny, on the user's word) | plan-lite: Status column on Steps (1-4 done with date + commit, 5 doing) |
| v02 | 2026-11-29 14:09 | Claude (KAS-supervisor-Sofia) | Where things live: videos on DCS4 with a Note5 symlink (user's decision); media on DCS4's CPU; kas.db stays on Note5. 2026-11-30: videos stay on Note5 after all ("keep videos"), and DCS4 holds a verified copy; no symlink. 2026-11-30 14:35: GPU rule: DCS4 GPU is KAS-only (user: GTM is done), no idle gate, still one job at a time via gpu.lock |
| v01 | 2026-11-28 | Claude | Earlier history |