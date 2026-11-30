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
| 5 | **Full course.** Detached run with a log: all modules shown on the courses page, then immersions (diarized), then bonus. | Lesson counts match the courses page; spot-check 10 citations | doing |

Access for CIM: plain CLI query script first; MCP only when CIM actually calls it.

## Rules (from GTM, keep)

*   Never edit GTM code or touch its runs; copy only. GTM's venvs, Ollama and models are read-only. DCS4's GPU is KAS's alone since 2026-11-30 (GTM's assimilation is complete), so jobs run back to back with no idle gate, one at a time through `gpu.lock`.
*   Whisper large-v3, never turbo; never force language.
*   Dedup by SHA-256 before labeling.
*   Only take courses the user's courses page shows; never log tokens; never ask for a password.
*   Paid API jobs: estimate + cap + user approval first.

## Later (only when asked)

Generalized core, GPU job service / queue, connector contract, multi-machine config, GTM `infonova` migration, APEX.

## Where things live

Since 2026-11-30 (user: "set DCS4 as our production and have Note5 as interface"), DCS4 is the KAS home and Note5 is the interface. The switchover runs after step 5's audit (~12-01 04:00). Until then, step 5 keeps writing on Note5.

*   Code: DCS4 `D:\Projects\KAS-Knowledge-Assimilation` (git clone, KAS-only venv in `.venv`, deps in `kas-requirements.txt`), next to the other projects. Development stays on Note5 `C:\Projects\KAS-Knowledge-Assimilation`; DCS4 gets updates by `git pull`.
*   Corpus: DCS4 `C:\KAS-Corpus\<corpus>\` (`kas.db`, `raw\`, `media\` audio/frames/transcripts/videos, `lessons\`, `repo\`). It stays on C: because D: has 63 GB free and the corpus is about 210 GB (user's choice "a", 2026-11-30). `config.py`'s default path is the same on both machines, so the corpus needs no config change. `kas.db` lives on DCS4's local disk only: SQLite on a network share isn't safe, so Note5 never opens it directly.
*   Videos: 282 files, 199.7 GB, on DCS4 `C:\KAS-Corpus\<corpus>\media\videos` (size + SHA-256 verified 282 of 282 in `store-verify.csv`).
*   Note5 copy: Note5 `C:\KAS-Corpus` (including the videos) stays as it is until the user decides; nothing there is deleted. At the switchover, a final sync plus a count/hash check brings DCS4 up to date.
*   GPU and CPU stages (media, transcribe, diarize, describe, check, embed): run on DCS4 with `gpu.lock`. Transcribe and diarize use GTM's venv-whisper and venv-diar read-only; Ollama is local. Until the switchover, the queue runs from Note5 over ssh tunnels.
*   Secrets: `curseduca.json` lives at Note5 `C:\Projects\data\secrets` and is mirrored at DCS4 `D:\Projects\data\secrets` (user, 2026-11-30). `config.SECRETS` picks the folder by host, and `KAS_SECRETS` overrides it. Only the fetch reads it; it is never printed or logged.
*   Interface (Note5): the query CLI runs on DCS4 over ssh. The fetch stays on Note5, because the Curseduca token is there, and new downloads are copied to DCS4.

## Open decisions

None.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v04 | 2026-11-30 18:20 | Claude (KAS-supervisor-Sofia, on the user's word) | Where things live: DCS4 is the KAS home (code D:\Projects\KAS-Knowledge-Assimilation, corpus C:\KAS-Corpus, choice "a"), Note5 is the interface and keeps its copy; switchover after step 5. Secrets: Note5 C:\Projects\data\secrets, mirrored at DCS4 D:\Projects\data\secrets, chosen per host (52c9179) |
| v03 | 2026-11-30 14:53 | Claude (KAS-owner-Anny, on the user's word) | plan-lite: Status column on Steps (1-4 done with date + commit, 5 doing) |
| v02 | 2026-11-29 14:09 | Claude (KAS-supervisor-Sofia) | Where things live: videos on DCS4 with a Note5 symlink (user's decision); media on DCS4's CPU; kas.db stays on Note5. 2026-11-30: videos stay on Note5 after all ("keep videos"), and DCS4 holds a verified copy; no symlink. 2026-11-30 14:35: GPU rule: DCS4 GPU is KAS-only (user: GTM is done), no idle gate, still one job at a time via gpu.lock |
| v01 | 2026-11-28 | Claude | Earlier history |