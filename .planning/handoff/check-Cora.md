# Handoff: check-Cora

Updated: 2026-11-29 11:45 · state: done · last commit: 5796b46 feat(step5): check_corpus.py counts per slug/stage (--strict) and cite sampler; read-only DB
Brief: `.planning/prompts/check-Cora-brief.md`

## Progress

- [x] 01 counts per slug and stage, with --strict (5796b46): `counts` exit 0, 5 slugs + TOTAL; live TOTAL tree 285 / video 282 / lesson_json 184 / mp4 181 / manifest 14 / transcript 11 / registered 11 / md 11 / described 11 / embedded 11; `--strict` exit 1 (short=36)
- [x] 02 cite sampler (5796b46, same commit: one file): `cite --n 10 --seed 1` exit 0, 10 facts of 179 (modules 362, 371), each with ±60 s transcript lines
- [x] tests: `python tests/test_check_corpus.py` = 5 passed (pytest not installed on Note5); read-only checked by a write attempt that raises `readonly` and a missing DB that is not created

## Next

1. none in this lane; re-run `python kas/check_corpus.py counts --strict` as stages fill (counts move while other lanes write)

## Blockers

- none

## Notes for the next session

- Global options go before the subcommand: `check_corpus.py --corpus DIR --db FILE counts`.
- Stage counts are lesson ids intersected with the slug's tree.json lessons; transcript stem = manifest `audio` stem, else sha256[:16].
- embedded = embed ref `item:<id>` or `facts:item:<id>` (today only facts refs exist).
- Bash heredocs on this machine collapse `\\` in JSON; write fixtures with the Write tool.
