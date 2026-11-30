# Handoff: verify-Vera

Updated: 2026-11-30 13:50 · state: done · last commit: 9cc79ff feat(S4-01B): deterministic negation guard in verify_refs
Brief: `.planning/prompts/verify-Vera-brief.md`

## Progress

- [x] 01 code: `kas/verify_facts.py` `verify_refs(con, refs, model, parallel, ..., check_model=None)`; tests 13 passed (f1888f4, c6c05f1, c0651ef, f00214f, 9cc79ff)
- [x] runs: 14b r1 112/104/8; 14b r2 (--redo) 104/101/3; 32b (user option b, --redo) 101/98/3: all kept item:22 @00:19
- [x] option a (user): negation guard, run first inside verify_refs plus `--guard-only`. 362/371: guarded=98 dropped=3 (item:22 @00:19, item:16 @06:39, item:31 @03:09); re-embedded, exit 0
- [x] S4B-01 item:22 @00:19 in verify-dropped.jsonl (negation_guard), gone from dossier
- [x] S4B-02 362 = 6 of 6; counts 12/8/9/3/5/11
- [x] S4B-03 query "desocupação" --check exit 0, citations_valid=10 of 10, 11.1/11.2/11.5 + 1.4
- [x] S4B-04 tests 13 passed

## Next

1. none: plan 01 done. Gaia calls verify_refs (guard + check) after each describe batch

## Blockers

- none

## Notes for the next session

- The guard over-drops fair paraphrases (item:16 @06:39, item:31 @03:09 this run): expect ~1-3 % of facts
- `--embed-refs a,b` re-embeds changed facts under lock + gate + tunnel; `--guard-only --all` for the full course (no GPU)
- qwen3:32b check: ~3.5 min per lesson on DCS4 (35 min for 11 lessons) vs ~10 s with 14b
- `embed.py --refs` with `facts:` refs does nothing; use `embed.py --course` or gpu_queue.reembed_facts
- Query check needs Ollama (no local Ollama on Note5): run it under lock + gate through the 11438 tunnel
