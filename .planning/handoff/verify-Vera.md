# Handoff: verify-Vera

Updated: 2026-11-29 14:20 · state: running · last commit: f1888f4 feat(S4-01B): verify_facts.py second-model fact check (drop unsupported), tests
Brief: `.planning/prompts/verify-Vera-brief.md`

## Progress

- [x] 01 code: `kas/verify_facts.py` (`verify_refs(con, refs, model, parallel)`), `tests/test_verify_facts.py` 8 passed (f1888f4)
- [ ] 01 run on 362/371: started detached 14:17, PID 20532, waiting for gpu.lock (gpu-Gaia pid 12784, diarize batch)
- [ ] 01 checks: S4B-01 bad fact dropped, S4B-02 >= 3 facts per 362 lesson, S4B-03 query check, S4B-04 tests

## Next

1. Watch `C:\KAS-Corpus\learning\verify-run.log` (stdout `verify-out.log`, stderr `verify-err.log`) for `verified=`, then `EMBED exit 0`
2. Check: `grep "está ocupado antes" verify-dropped.jsonl`; `python kas/verify_facts.py --modules 362 --counts`; `python kas/describe_course.py --stats --modules 362`; `python kas/describe_course.py query "desocupação" --k 10 --check`
3. Message KAS-supervisor-Sofia "plan 01 done <sha>" with the verified/kept/dropped line

## Blockers

- none

## Notes for the next session

- Risk: item:10 (1.2 Quem somos nós) had exactly 3 facts before the run; one drop breaks S4B-02. Don't relabel (describe_course is Lara's): report it to the supervisor
- Backup of the 11 dossiers before the run: scratchpad `dossier-backup.json` (session-local)
- Re-embed uses `embed.py --course --modules 362,371` after deleting `facts:<ref>` embed rows. `embed.py --refs` with `facts:` refs is a no-op (ref_text has no text for them), which also affects gpu_queue.redo_locked: report to the supervisor
- `check: "unverified"` facts get retried on the next run; only `supported` ones are skipped (unless `--redo`)
- Lock: verify_facts takes the lock first, then runs the 5x60 s gate, and releases if the GPU is busy. Tunnel on port 11438, stopped at exit
