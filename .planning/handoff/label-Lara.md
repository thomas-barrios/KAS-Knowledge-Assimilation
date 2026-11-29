# Handoff: label-Lara

Updated: 2026-11-29 11:33 · state: done · last commit: see `git log -1 -- .planning/handoff/label-Lara.md`
Brief: `.planning/prompts/label-Lara-brief.md`

## Progress

- [x] **PLAN step 4 done** (all 5 Done-when checks pass, 2026-11-29 11:32)
- [x] 01 describe_course.py on Module 01 (73af2e8, e330c79): 6 of 6; facts per lesson 7/5/10/26/16/33
  - spot check (9 facts, legal_refs + figures first): every number in the transcript, t on the right line, no invented article numbers. A leading `[mm:ss]` in 40 texts was stripped (code + rows)
- [x] 02 Module 11 (371): media 5 ok, transcribe-dcs4 5 done (11 lesson.md), described 5 (16/9/16/19/22 facts, 0 dropped)
  - spot check 371: numbers grounded; one t 26 s late (LGPD said @03:52, cited @04:18; still a valid citation)
- [x] 03 embed.py `--course` / `--refs` (this commit): 22 refs embedded (11 transcripts + 11 `facts:` refs), 0 failed
  - `describe_course.py --stats` → `lessons_described=11 of 11`
  - `describe_course.py query "desocupação" --k 10 --check` → exit 0, 8 lines from 371 (11.1, 11.2, 11.4), `citations_valid=10 of 10`
  - `embed.py --query "desocupação" --k 5` → exit 0, 5 hits, 4 from 371
  - `lessons.py search "plano de ação"` → `1.1 - O plano @00:00` (step 3 intact)

## Next

1. Gaia (step 5): `python kas/describe_course.py --modules <ids>` then `python kas/embed.py --course --modules <ids> --keep-alive 5m`, each under gpu.lock

## Blockers

- none

## Notes for the next session

- Ollama: `OLLAMA_HOST` must point at DCS4's Ollama (this lane used `ssh -N -L 11435:127.0.0.1:11434 dcs4`; tunnel stopped at lane end).
- describe_course.py waits for DCS4 GPU <= 10 % x5 (60 s) itself; embed.py does not (wrap it: `describe_course.gpu_wait()` first). Neither takes gpu.lock: the caller must.
- `describe_course.py query` ranks over `facts:` embeddings of `--modules` (default 362,371); pass `--modules` for other modules.
- `common.chat_json` has a `keep_alive` kwarg (default 30m unchanged); describe_course uses 5m.
- Fact embeddings: ref `facts:item:<id>`, chunk i = i-th fact in CATEGORIES order (`describe_course.fact_rows`). Redoing a lesson's facts needs its `facts:` embed rows deleted first.
- No pytest on Note5: call the `test_*` functions of `tests/test_describe_course.py` directly.
