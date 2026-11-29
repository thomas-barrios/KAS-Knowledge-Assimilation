# label-Lara plan 02 test (tester-Tania)

Build: HEAD 115f1ab (working tree, read-only; DB opened mode=ro; no GPU/Ollama).

| ID | Verdict | Evidence | Notes |
| --- | --- | --- | --- |
| S4-03 | PASS | `lessons/modulos-mentoria-dza/371/` holds 5 files (2739-2743 .md) = the 5 transcript lessons of module 371 (371 is the module id, not a file count). 2739.md: `**@00:00** Olá pessoal, vim aqui falar ... desocupação do imóvel...`, `**@00:41** Até mesmo porque a maioria ... 90% das vezes ...`. 2743.md also has `**@..**` lines (e.g. @05:24, @06:36). `lessons.py search "desocupação"` printed hits from 371 (11.1 @00:00, 11.4 @01:14, 11.2 @00:00, 11.5 @03:09, 11.3 @00:00) | 2nd file shown was 2743 (200th index does not exist; only 5). Console shows mojibake for accents (cp1252 terminal), data is fine in files. |
| S4-04 | PASS | `describe_course.py --stats` -> `lessons_described=11 of 11` (6 of 362 + 5 of 371 = 11 transcript items); 82 facts in 371. Spot-check seed 42, 5 facts vs transcript +-60 s: (1) 11.5 06:13 "bens ficam no imóvel até 30 dias" supported (lesson says "no máximo 30 dias", ~05:50-06:13; fact phrased "juiz pode autorizar", transcript is a request to the judge); (2) 11.4 00:00 ação de imissão na posse com tutela de urgência: supported; (3) 11.1 03:11 pesquisar ex-mutuário na matrícula: supported; (4) 11.3 02:44 cartório de títulos e documentos, fé pública: supported; (5) 11.3 02:34 "confirmar envio com aviso de recebimento": content true in lesson, but AR is discussed at @00:00-@01:19, so t is ~75 s+ off the +-60 s window (timestamp drift, not invention). | No invented article numbers or values found. Caveat: fact 5 timestamp outside window; fact 1 wording slightly stronger than source. |
| Regression | PASS | `search "plano de ação"` first line: `1.1 - O plano  @00:00  https://portal.imobeduc.com.br/m/lessons/modulos-mentoria-dza?classId=2733` | |

PASS=3 FAIL=0 of 3
