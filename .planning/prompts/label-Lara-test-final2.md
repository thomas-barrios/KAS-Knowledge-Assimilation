# label-Lara final test, round 2 (step 4) · tester: Tania · HEAD b720ecf · Ollama via own tunnel 11437 (closed after use)

| ID | Verdict | Evidence | Notes |
| --- | --- | --- | --- |
| S4-01 | FAIL | DB: 6 of 6 describe rows for 362, all 7 categories; facts per lesson 15/8/11/3/6/15 (all >= 3); 112 facts, 0 bad `t` (format and <= last stamp); quote_ok=112 of 112; old 1.4 "desocupado no edital" fact gone. Random 5 (seed 7): 4 supported (1.3 @05:51, 11.3 @08:59, 11.5 @02:25, 1.4 @16:48), 1 NOT: `11.1 @00:19 checklists "verificar se o imóvel está ocupado antes de arrematar"` (quote: "não deixe de arrematar um imóvel porque ele está ocupado") | Quote is verbatim and in window, but the transcript says the opposite emphasis (do not be deterred by occupancy; do not contact the occupant before bidding); it never says to verify occupancy. Quote check cannot catch a claim that distorts its quote. 11.4 (item:19) has 0 facts (known, not counted against S4-01) |
| S4-02 | PASS | `--stats --modules 362` prints `lessons_described=6 of 6`, exit 0 | |
| S4-03 | PASS | 371 has 5 .md (2739-2743), `**@mm:ss**` lines 9/7/9/12/9; `lessons.py search "desocupação"` prints 5 hits from 371 (11.1, 11.4, 11.2, 11.5, 11.3) with `@mm:ss` | |
| S4-04 | PASS | `--stats` prints `lessons_described=11 of 11`; 6+5 transcript items = 11 | 11.4 row exists but has 0 facts |
| S4-05 | PASS | exit 0, 5 hits, 4 from 371 (items 22, 28, 22, 19) | |
| S4-06 | PASS | exit 0, 10 lines, 7 from 371 (11.1, 11.2, 11.5), `citations_valid=10 of 10`. 6 lines checked vs transcript +-60 s, all supported: 11.2 @03:52, 11.1 @00:41, 11.1 @01:12, 11.5 @01:19, 11.2 @00:05, 1.4 @11:39 | Line `11.1 @00:19 verificar se o imóvel está ocupado antes de arrematar` is the same unsupported fact as in S4-01 (appears in this output) |
| Regression | PASS | `lessons.py search "plano de ação"` prints `1.1 - O plano  @00:00` | |

quote_ok=112 of 112

PASS=6 FAIL=1 of 7
