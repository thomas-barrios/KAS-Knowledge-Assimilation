# Handoff: label-Lara

Updated: 2026-11-29 11:57 · state: done, lane closed (S4-01 open for the user, see Next) · last commit: see `git log -1 -- .planning/handoff/label-Lara.md`
Brief: `.planning/prompts/label-Lara-brief.md`

## Progress

- [x] **PLAN step 4 done**: Done-when checks re-run after round 2 (2026-11-29 11:54, log `C:\KAS-Corpus\learning\label-checks.log`)
  - `describe_course.py --stats` → `lessons_described=11 of 11` (facts 15/8/11/3/6/15 · 0/7/22/14/11)
  - `query "desocupação" --k 10 --check` → exit 0, 7 lines from 371 (11.1, 11.2, 11.5), `citations_valid=10 of 10`
  - `embed.py --query "desocupação" --k 5` → exit 0, 5 hits, 4 from 371
  - `lessons.py search "plano de ação"` → `1.1 - O plano @00:00`
- [x] 01 describe_course.py on 362 (73af2e8, e330c79) · 02 Module 371 pipeline + describe · 03 embed `--course` (in auto-sync 115f1ab)
- [x] Round 2 (S4-06 FAIL: invented edital checklist fact in 1.4):
  - dbf76f1: each fact carries a verbatim `quote`; dropped unless found (accent/case-folded) in the transcript within ±60 s of t; t snaps to the quote's line; prompt forbids unspoken checklist/procedure items; tests
  - 0c204d6: `--all` (every registered transcript; 362/371 default unchanged); test
  - 736d7d6: a lesson with < 3 grounded facts is labeled once more (richer result kept); `--refs`; test
  - redo 362+371: 24 ungrounded facts dropped; the 1.4 edital fact is gone. 8 tests pass

## Next

1. Lane closed by KAS-supervisor-Sofia (2026-11-29). Final re-test 6/7, quotes 112/112 grounded. 11.4 relabel (`--refs item:19 --redo --parallel 1` + re-embed) goes to gpu-Gaia plan 03
2. User: S4-01 open after 2 rounds. 1 fact distorts its grounded quote: 11.1 @00:19 "não deixe de arrematar… porque ele está ocupado" became "verificar se o imóvel está ocupado antes de arrematar" [checklists]. Quote grounding cannot catch a wrong paraphrase of a real quote

## Blockers

- **11.4 Desocupação judicial I has 0 facts** (supervisor / user decide). In the run (parallel 2), the model returned empty fact lists on both attempts, twice. A solo diagnosis call (parallel 1, same prompt) returned 14 facts, 13 of them grounded. Likely cause: concurrent requests on DCS4's Ollama. Proposed fix, not done since round 2 is the last: `python kas/describe_course.py --refs item:19 --redo --parallel 1` in a Gaia gap, then re-embed `facts:item:19`. Gaia's full-course run may want `--parallel 1` too. Done-when still passes without it.

## Notes for the next session

- Ollama: point `OLLAMA_HOST` at DCS4 (this lane used its own ssh tunnel on 11435/11436, stopped). The caller holds `gpu.lock`; describe_course does its own idle wait, embed.py does not.
- Fact embeddings: ref `facts:item:<id>`, chunk i = i-th fact in CATEGORIES order. A redo needs that lesson's `facts:` embed rows deleted first, then `embed.py --course`.
- Some grounded facts are thin (e.g. 11.1 "desocupação do imóvel" = its own quote): not wrong, but low value.
- No pytest on Note5: call the `test_*` functions of `tests/test_describe_course.py` directly.
