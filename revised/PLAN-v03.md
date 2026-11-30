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

*   Code and development: Note5 `C:\Projects\KAS-Knowledge-Assimilation`.
*   Corpus: Note5 `C:\KAS-Corpus\<corpus>\` (`kas.db`, `raw\`, `media\` audio/frames/transcripts, `lessons\`, `repo\`). `kas.db` stays local: SQLite on a network share isn't safe.
*   Videos: kept after processing on Note5 `media\videos` (282 files, 199.7 GB). A verified second copy is on DCS4 `C:\KAS-Corpus\<corpus>\media\videos` (KAS-only folder; size + SHA-256 match for 282 of 282 in `store-verify.csv`). No symlink and no deletes: the user decided on 2026-11-30 to keep the videos on Note5 ("keep videos"), replacing the 2026-11-29 plan to centralize on DCS4.
*   Media (audio + keyframes): CPU work, on DCS4 for big batches (Note5's laptop CPU managed about 0.25 GB of video per minute), with outputs copied back to Note5 `media\`.
*   GPU stages (transcribe, diarize, label): on DCS4 with GTM's env. Started from Note5 remotely (ssh / PowerShell remoting) or directly on DCS4. Flow: copy audio to a DCS4 work folder → run → copy outputs back to Note5 `C:\KAS-Corpus` (robocopy). No job service or queue.

## Open decisions

None.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v03 | 2026-11-30 14:53 | Claude (KAS-owner-Anny, on the user's word) | plan-lite: Status column on Steps (1-4 done with date + commit, 5 doing) |
| v02 | 2026-11-29 14:09 | Claude (KAS-supervisor-Sofia) | Where things live: videos on DCS4 with a Note5 symlink (user's decision); media on DCS4's CPU; kas.db stays on Note5. 2026-11-30: videos stay on Note5 after all ("keep videos"), and DCS4 holds a verified copy; no symlink. 2026-11-30 14:35: GPU rule: DCS4 GPU is KAS-only (user: GTM is done), no idle gate, still one job at a time via gpu.lock |
| v01 | 2026-11-28 | Claude | Earlier history |