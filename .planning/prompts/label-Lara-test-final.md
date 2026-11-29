# label-Lara final test (step 4) · tester: Tania · HEAD c910426 · Ollama via own tunnel 11437 (closed after use)

| ID | Verdict | Evidence | Notes |
| --- | --- | --- | --- |
| S4-01 | PASS | DB: 6 of 6 describe rows for 362, all 7 categories, facts per lesson 7/5/16/10/26/33 (all >= 3), 0 bad `t` (format and <= last stamp). 5 random facts (seed 7) checked vs transcript +-60 s: all supported, no invented numbers | 1.6 @07:06 "ate 6%" is slightly loose wording ("6% do corretor") but supported |
| S4-02 | PASS | `--stats --modules 362` prints `lessons_described=6 of 6`, exit 0 | |
| S4-03 | PASS | 371 has 5 .md (2739-2743), each with `**@mm:ss**` lines (9,7,9,12,9); `lessons.py search "desocupação"` prints hits 11.1, 11.4, 11.2, 11.5, 11.3 with `@mm:ss` | |
| S4-04 | PASS | `--stats` prints `lessons_described=11 of 11`; transcript items 362+371 = 6+5 = 11 (N >= 10) | |
| S4-05 | PASS | exit 0, 5 hits, 4 from 371 (items 19, 22, 28, 22) | |
| S4-06 | FAIL | exit 0, 10 lines, 8 from 371 (4 lessons), `citations_valid=10 of 10`. Support check, 6 lines vs transcript +-60 s: 5 supported (11.4 @01:44, @04:25, @02:55, @00:22; 11.1 @02:41); 1 NOT supported: `1.4 - Crenças Limitantes @08:47 "Verificar se o imóvel está desocupado no edital antes de arrematar." [checklists]` - transcript there says to enter a vacant property with a witness; nothing about checking the edital | mechanical criteria met; fails the content check (fact not in transcript near t) |
| Regression | PASS | `lessons.py search "plano de ação"` prints `1.1 - O plano  @00:00` | |

PASS=6 FAIL=1 of 7
