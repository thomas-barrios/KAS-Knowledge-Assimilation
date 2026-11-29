# Handoff: label-Lara

Updated: 2026-11-29 11:40 · state: running · last commit: see `git log -- kas/describe_course.py`
Brief: `.planning/prompts/label-Lara-brief.md`

## Progress

- [ ] 01 describe_course.py on Module 01: code + tests done; run on 362 started (PID 13812, log `C:\KAS-Corpus\learning\label-describe-362.log`)
- [ ] 02 Module 11 (371): media, transcribe-dcs4, register, md, describe
- [ ] 03 embed.py (course refs + `facts:<ref>` chunks) and `describe_course.py query --check`

## Next

1. When PID 13812 ends: `python kas/describe_course.py --stats --modules 362` = 6 of 6; spot check 5 facts (no invented article numbers, >= 3 facts/lesson)

## Blockers

- none

## Notes for the next session

- Ollama = ssh tunnel started by this lane: `ssh -N -L 11435:127.0.0.1:11434 dcs4` (PID 14504), `OLLAMA_HOST=http://127.0.0.1:11435`. Stop it when the lane ends.
- `common.chat_json` got a `keep_alive` kwarg (default 30m unchanged); describe_course uses 5m.
- No pytest on Note5: run `tests/test_describe_course.py` functions directly (see handoff history in chat) or `python -m pytest` if installed.
- Fact embeddings plan: embed ref `facts:item:<id>`, chunk i = i-th fact in CATEGORIES order (`describe_course.fact_rows`).
- describe_course waits for DCS4 GPU <= 10 % x5 (60 s) before labeling (`gpu_wait`).
