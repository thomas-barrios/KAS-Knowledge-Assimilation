# label-Lara plan 01 test (tester-Tania) · commit 05febe5 · DB reads and CLI only

| ID | Verdict | Evidence | Notes |
| --- | --- | --- | --- |
| S4-01 | PASS | DB read of `describe` (model=describe_course.MODEL) for the 6 refs of module 362 (item:1,4,7,10,13,16). Facts per lesson: 26, 7, 16, 5, 10, 33 (min 5 >= 3). Every fact has text, lesson and t; all t match `\d+:\d\d` and are <= the last transcript stamp (bad_t=0 in all 6). Spot check, random.seed(42), 5 facts, each shown against transcript lines within 60 s: item:16 checklists 13:10, item:1 checklists 09:16, item:1 concepts 02:05, item:16 examples 10:24, item:7 concepts 01:07. | 5 of 5 claims are in the transcript near t. No article number or value invented. The item:16 13:10 fact ("use organized tools and processes to find valid opportunities") is generic and only loosely backed by "we will supply the tools" and the planilha da Caixa, but it states no false claim. Console shows mojibake (cp1252); the DB text is fine. |
| S4-02 | PASS | `python kas/describe_course.py --stats --modules 362` printed 6 per-lesson lines and `lessons_described=6 of 6`, exit 0. | |
| Regression | PASS | `python kas/lessons.py search "plano de ação"` exit 0, first hit `1.1 - O plano  @00:00  https://portal.imobeduc.com.br/...`. | Hit title "1.1 - O plano" and @00:00 as required. |

PASS=3 FAIL=0 of 3
