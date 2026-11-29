# Handoff: verify-Vera

Updated: 2026-11-29 14:56 · state: blocked · last commit: c6c05f1 fix(S4-01B): stricter verify prompt
Brief: `.planning/prompts/verify-Vera-brief.md`

## Progress

- [x] 01 code: `kas/verify_facts.py` (`verify_refs(con, refs, model, parallel)`), tests 8 passed (f1888f4, c6c05f1)
- [x] 01 runs: round 1 `verified=112 kept=104 dropped=8`; round 2 (stricter prompt, --redo) `verified=104 kept=101 dropped=3`; total 11 dropped in `verify-dropped.jsonl`, changed facts re-embedded (exit 0)
- [ ] S4B-01 FAIL after 2 rounds: item:22 @00:19 "verificar se o imóvel está ocupado antes de arrematar" judged `supported` both times; still in dossier (and query rank 6)
- [x] S4B-02 362 = 6 of 6; counts 13/8/9/3/5/12 (item:10 kept all 3)
- [x] S4B-03 query "desocupação" --check exit 0, citations_valid=10 of 10, lessons 11.1, 11.2, 11.5 + 1.4
- [x] S4B-04 `python tests/test_verify_facts.py` 8 passed

## Next

1. Wait for the human's decision on S4B-01 (round limit reached), passed on via KAS-supervisor-Sofia

## Blockers

- S4B-01: qwen3:14b doesn't catch the negation inversion, even with an explicit rule plus paraphrase-first. Human picks: (a) deterministic negation guard (quote has "não"/"nunca" and the fact doesn't → drop as not_stated), (b) a larger model on DCS4 (if GTM has one), (c) one call per fact, (d) accept and drop this one fact by hand

## Notes for the next session

- Dossier backup from before round 1: scratchpad `dossier-backup.json` (session-local)
- `embed.py --refs` with `facts:` refs does nothing (ref_text gives None); verify re-embeds via `embed.py --course` after deleting stale `facts:` rows. gpu_queue.redo_locked has the same bug (reported to the supervisor)
- Query check needs Ollama (no local Ollama on Note5): run it under lock + gate through the 11438 tunnel
- `check: "unverified"` facts are retried; `supported` ones are skipped unless --redo
