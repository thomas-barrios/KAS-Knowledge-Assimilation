# Handoff: label-Lara

Updated: 2026-11-29 11:20 · state: running · last commit: see `git log -1 -- .planning/handoff/label-Lara.md`
Brief: `.planning/prompts/label-Lara-brief.md`

## Progress

- [x] 01 describe_course.py on Module 01 (73af2e8, e330c79): `--stats --modules 362` = `lessons_described=6 of 6`; facts per lesson 7/5/10/26/16/33, 0 dropped t, 0 failed
  - spot check (9 facts, legal_refs + figures first): every number in the fact text is in the transcript, every t lands on the line that says it, no invented article numbers (the only legal_ref names "Lei de Alienação Fiduciária", which the transcript says at 11:39). 40 texts had a leading `[mm:ss]`; stripped in code and the stored rows
- [ ] 02 Module 11 (371): media done (5 ok, `label-media-371.log`); transcribe-dcs4 running (PID 23508, `label-transcribe-371.log`), then `describe_course.py` on 371
- [ ] 03 embed.py `--course` (code written, uncommitted) and `describe_course.py query "desocupação" --k 10 --check`

## Next

1. When PID 23508 logs `wrote N lesson.md`: `python kas/describe_course.py --modules 371` (detached, log `label-describe-371.log`), then `--stats` = 11 of 11

## Blockers

- none

## Notes for the next session

- Ollama = ssh tunnel started by this lane: `ssh -N -L 11435:127.0.0.1:11434 dcs4` (PID 14504), `OLLAMA_HOST=http://127.0.0.1:11435`. Stop it when the lane ends.
- `common.chat_json` got a `keep_alive` kwarg (default 30m unchanged); describe_course uses 5m.
- No pytest on Note5: call the `test_*` functions of `tests/test_describe_course.py` directly (a dummy object with `setattr` for monkeypatch).
- Fact embeddings: embed ref `facts:item:<id>`, chunk i = i-th fact in CATEGORIES order (`describe_course.fact_rows`). Redoing a lesson's facts needs its `facts:` embed rows deleted first.
- describe_course waits for DCS4 GPU <= 10 % x5 (60 s) before labeling (`gpu_wait`).
