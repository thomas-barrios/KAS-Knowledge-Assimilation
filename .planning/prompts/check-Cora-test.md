# check-Cora test (tester-Tania)

HEAD tested: a9e0abe (includes 5796b46). Python 3.13; pytest not installed, test functions run directly.

| ID | Verdict | Evidence | Notes |
| --- | --- | --- | --- |
| S5-C1 | PASS | `counts` exit 0; 5 slug rows + TOTAL; columns match. Independent Python recount (same minute): tree/video/lesson_json/mp4 per slug = 20/19/17/16, 19/18/19/18, 75/75/0/0, 149/148/149/148, 22/22/0/0 = Cora's columns exactly; manifest ok/dup lesson ids = 20, md files = 11 = Cora TOTAL. | transcript/registered/described/embedded (11) taken from Cora; not recounted from DB beyond md. Output piped to a cp1252 console shows slug text fine. |
| S5-C2 | PASS | `counts --strict` exit 1 now (short=36). Test `test_strict_exits_1_while_short_and_0_when_complete` ran OK on temp fixture. | Exit-0 case proved only by the fixture test, as specified. |
| S5-C3 | PASS | `cite --n 10 --seed 1` exit 0, 10 entries each with lesson title, @mm:ss, FACT, and `[mm:ss]` lines. Checked items 13, 31, 1 against `content.text` (FTS, ref `item N`): fact text matches the transcript, printed lines are verbatim, window bounds within ±60 s (e.g. @02:05 shows 01:07..03:02). | Console mojibake is the Windows pipe encoding, not the script. |
| S5-C4 | PASS | pytest missing; 5 test functions run directly, all OK (>= 4). | |
| S5-C5 | PASS | `connect_ro` uses `sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)` (check_corpus.py:32); only DB connection in the file. `test_db_opened_read_only` runs OK: INSERT raises "readonly", missing DB is not created. | Test also string-matches the source, a weak but additional check. |

PASS=5 FAIL=0 of 5
