# label-Lara test items (step 4) · tester: Tania · from `.planning/prompts/label-Lara-brief.md`

Corpus: `C:\KAS-Corpus\learning` (kas.db, lessons\). Run every command from `C:\Projects\KAS-Knowledge-Assimilation`. Never read `C:\KAS-Corpus\secrets\*`. Commands that need Ollama need `OLLAMA_HOST` pointed at the lane's tunnel; if it isn't up, use DB reads only and say so.

| ID | Plan | Check | PASS when |
| --- | --- | --- | --- |
| S4-01 | 01 | `describe` rows for the 6 Module 01 (362) transcript items: dossier JSON with categories concepts, legal_refs, procedures, checklists, figures, risks, examples; each fact `{text, lesson, t}` | 6 of 6 rows; every lesson has ≥ 3 facts; every `t` matches `\d+:\d\d` and is ≤ the last `[mm:ss` in that transcript; 5 random facts checked against the transcript near `t` (±60 s): the claim is in the text, with no invented article number or value |
| S4-02 | 01 | `python kas/describe_course.py --stats --modules 362` | prints `lessons_described=6 of 6`, exit 0 |
| S4-03 | 02 | Module 11 (371) lesson.md under `lessons\modulos-mentoria-dza\371\` | one .md per transcript lesson of 371, each with `**@mm:ss**` lines; `python kas/lessons.py search "desocupação"` prints ≥ 1 hit from 371 with `@mm:ss` |
| S4-04 | 02 | `describe` rows for 371 | `python kas/describe_course.py --stats` prints `lessons_described=N of N`, N ≥ 10, N = transcript items of 362+371 |
| S4-05 | 03 | `python kas/embed.py --query "desocupação" --k 5` | exit 0, 5 hits, ≥ 3 of them from 371 |
| S4-06 | 03 | `python kas/describe_course.py query "desocupação" --k 10 --check` | exit 0; ≥ 5 lines matching `^.+ @\d+:\d\d\s` from ≥ 2 lessons of 371; prints `citations_valid=K of K` |

Regression (every pass): `python kas/lessons.py search "plano de ação"` prints `1.1 - O plano @00:00`.
