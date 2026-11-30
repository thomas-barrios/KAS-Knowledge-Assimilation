# store-Dana test (tester-Tania, HEAD 2d337dc)

| ID | Verdict | Evidence | Notes |
| --- | --- | --- | --- |
| ST-01 | PASS | store-verify.csv 282 rows, match=True 282; Note5 videos 282 files; DCS4 listing over ssh 282 files, names+sizes identical to Note5 and CSV; seed-7 sample 2972, 2863, 3017: SHA256 equal on both sides and equal to CSV | |
| ST-02 | PASS | manifest.jsonl 282 rows (281 ok, 1 dup), 282 unique lesson ids; 19 turma38 rows: lesson.json, audio .opus and frames folders all exist; check_corpus counts TOTAL manifest 282 | |
| ST-03/ST-04 | PASS (N/A, videos kept) | store-deletes.log absent; videos folder is a real dir (not symlink) with 282 mp4; tests/test_store_dcs4.py run directly (pytest missing): 4 passed (its "deleted 1" line is the test's own temp fixture) | |

PASS=3 FAIL=0 of 3
