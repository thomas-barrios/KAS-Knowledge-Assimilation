# verify-Vera plan 01 test (tester-Tania, 2026-11-30)

Note: HEAD at test time was ef8e73e (68e0def + a later docs/fix commit); verify code is from 9cc79ff. DB read-only via kas.config.DB_PATH (C:\KAS-Corpus\learning\kas.db).

## S4B-01 PASS
- verify-dropped.jsonl row 16: item:22, 11.1, t 00:19, "verificar se o imóvel está ocupado antes de arrematar", verdict negation_guard (quote "não deixe de arrematar um imóvel porque ele está ocupado").
- kas.db describe (model qwen3:14b) item:22 dossier: 5 facts, no fact containing "ocupado antes" / t 00:19 (search found nothing).
- All rows for modules 362 (lessons 1.x) / 371 (lessons 11.x), row# verdict (model):
  - 1 item:1 (1.4) not_stated (14b); 2 item:1 (1.4) partial (14b); 3 item:7 (1.5) not_stated (14b); 4 item:13 (1.3) partial (14b); 5 item:16 (1.6) partial (14b); 6 item:16 (1.6) partial (14b)
  - 7 item:22 (11.1) partial (14b); 8 item:25 (11.3) contradicted (14b)
  - 9 item:7 (1.5) not_stated (14b); 10 item:16 (1.6) partial (14b); 11 item:25 (11.3) partial (14b); 12 item:1 (1.4) not_stated (32b)
  - 13 item:25 (11.3) contradicted (32b); 14 item:25 (11.3) partial (32b)
  - 15 item:16 (1.6) negation_guard; 16 item:22 (11.1) negation_guard; 17 item:31 (11.5) negation_guard

## S4B-02 PASS
`describe_course.py --stats --modules 362` -> `lessons_described=6 of 6`.
`verify_facts.py --counts --modules 362`: 1.4=12, 1.1=8, 1.5=9, 1.2=3, 1.3=5, 1.6=11 facts (all `supported`); all >= 3.

## S4B-03 BLOCKED
`describe_course.py query "desocupação" --k 10 --check` -> exit 1, ConnectionRefused to 127.0.0.1:11434 (/api/embed). Ollama not reachable from this host (config points at localhost, not DCS4); not changed by tester.

## S4B-04 PASS
`python tests/test_verify_facts.py` -> `13 passed, 0 failed`, exit 0 (pytest not installed). Read tests: drop contradicted/not_stated + keep supported (test_drop_contradicted...); malformed keeps + logs MALFORMED/UNVERIFIED; already-verified skipped unless redo; guard drops item:22 (quote "não", fact none) with verdict negation_guard; both negated kept (KEEPS_NEG); guard runs before model; guard-only never calls Ollama.
Gap (minor): NEGATIONS = nao/nunca/jamais/nem; tests exercise "não" and "nunca" only, not "jamais"/"nem".

PASS=3 FAIL=0 BLOCKED=1 of 4 at HEAD ef8e73e
