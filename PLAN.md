# KAS — plan (KISS)

2026-11-28 · replaces `_OLD_KAS-Knowledge-Assimilation` (276 KB of planning, 0 lines of code)

## Goal

SmartLeilões (Smart Academy) course → searchable, labeled, citable corpus on Note5 (`C:\KASCorpus\learning`), built from copied GTM tooling.

## What went wrong last time

*   Full GSD ceremony (research ×6, PROJECT, REQUIREMENTS with 43 items, 7–9 phase roadmap, revised roadmap) for a copy-and-adapt job.
*   Designed for later needs up front: remote GPU queue, connector contract, multi-machine config layering, GTM migration, APEX.
*   Rule now: **no planning docs beyond this file; no feature until the corpus needs it.**

## Steps

| # | Step | Done when |
| --- | --- | --- |
| 1 | **Copy.** Code in `C:\Projects\KAS-Knowledge-Assimilation` (git) on Note5. Copy from GTM, unchanged except paths: `assimilate.py`, `repo.py`, `takeout_audio.py` (audio + keyframes), `transcribe.py`, `diarize.py`, `register.py`, `frames_repo.py`, `describe.py`, `embed.py`. One `config.py` holds `CORPUS_ROOT` (`C:\KASCorpus\learning` on Note5) and the DB path. | Scripts run against an empty `learning` DB with GTM's schema |
| 2 | **Fetch.** One new script `curseduca.py`: read token from a file (copied once from the logged-in browser), list the courses page, per lesson get watch + video metadata, download MP4, save `lesson.json`. 1–2 requests at a time, stop on 401. | Module 01 (6 lessons) downloaded with metadata |
| 3 | **Process Module 01.** audio → keyframes → transcribe (large-v3, auto language) → register → `lesson.md` (transcript with frames at timestamps). | FTS search finds a known phrase with `@mm:ss` |
| 4 | **Label + embed.** Copy of `describe.py` with a `course-auction` prompt (concepts, legal refs, procedures, checklists, figures, risks, examples; each fact `{text, lesson, t}`); run `embed.py`. | Query "desocupação" returns cited facts |
| 5 | **Full course.** Detached run with a log: all modules shown on the courses page, then immersions (diarized), then bonus. | Lesson counts match the courses page; spot-check 10 citations |

Access for CIM: plain CLI query script first; MCP only when CIM actually calls it.

## Rules (from GTM, keep)

*   Never edit GTM code or touch its runs; copy only. Heavy GPU jobs only when GTM's GPU is idle; one at a time.
*   Whisper large-v3, never turbo; never force language.
*   Dedup by SHA-256 before labeling.
*   Only take courses the user's courses page shows; never log tokens; never ask for a password.
*   Paid API jobs: estimate + cap + user approval first.

## Later (only when asked)

Generalized core, remote GPU from Note5, connector contract, multi-machine config, GTM `infonova` migration, APEX.

## Where things live

*   Code: Note5 `C:\Projects\KAS-Knowledge-Assimilation`.
*   Corpus: Note5 `C:\KASCorpus\<corpus>\` (`kas.db`, `raw\`, `media\`, `repo\`). C: has ~300 GB free.
*   GPU stages (transcribe, diarize, label): DCS4 with GTM's env, on a local copy of the audio; outputs copied back to Note5 `C:\KASCorpus` (robocopy). No remote job service.

## Open decisions

1.  Keep videos after processing, or audio + frames only (~40–50 GB).