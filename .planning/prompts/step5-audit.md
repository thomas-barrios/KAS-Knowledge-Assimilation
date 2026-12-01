# Step 5 audit (independent, read-only, 2026-12-01)

**1 PASS.** `check_corpus.py counts --strict` exit 0, short=0, TOTAL tree 285 / video 282 / lesson_json 285 / mp4 282 / manifest 282 / transcript 282 / registered, md, described, embedded 282. The 3 non-video lessons in tree.json have `videoId: null`: 4534 "Roadmap - Turma 38" (type 2), 4828 "Roadmap - Turma 39" (type 2), 3632 "Quiz de conhecimento" (type 3); no other lesson lacks a video. Lessons 2941 (status ok) and 3033 (status dup) have the same sha256 c015c741..., the same size 3338902047, the same audio stem c015c741e5b2d7cd.opus, and the same duration 12361.67 s. So 22 lessons = 21 transcripts is legitimate (the media step transcribes 281 unique blobs).

**2 PASS with caveat.** The repo records no per-slug lesson counts from the courses page. `raw/curseduca/courses.json` lists only modules (39: 19 bonus, 12 modulos, 6 outros, 1 each for turma38 and turma39) with no lesson counts. The only recorded total is "285 lessons in 5 courses" (handoff cc-Clara), which equals tree 285. Per slug the tree counts are 20, 19, 75, 149, 22 (tree.json is built from the platform's own lesson payloads). A per-slug comparison to the page is not possible from repo data. The recorded total matches. Bonus module 428 is on the page but has no lessons (noted in the handoff).

**3 PASS (10/10 supported)**, seed 7, 6740 facts:
1. item 497 @46:57, "negociar desocupação amigável": the transcript says "vamos começar a negociar desocupação amigável".
2. item 361 @42:38, complaint to the corregedoria: supported ("você faz uma denúncia ... corrigidoria ... TJSP").
3. item 556 @132:03, modulated cuts from the madeireira: supported ("manda cortado, furado ... é modulado ... qualquer pessoa monta").
4. item 691 @146:39, the telegram proved the content: supported ("peticionou nos autos, anexando o telegrama que comprovava o conteúdo").
5. item 184 @03:23, ITBI payment before the carta: supported ("O pagamento tem que ser prévio à emissão da carta de arrematação").
6. item 226 @00:35, the carta has the force of a public deed: supported (verbatim).
7. item 97 @03:12, bid increments: supported (any increment such as 1 centavo on the first bid, then only "incrementos de mil reais").
8. item 658 @71:13, possession writ costs a lot in Goiás: supported ("caríssimo emissão de posse").
9. item 268 @03:21, ask the administrator or the síndico: supported (verbatim).
10. item 526 @00:00, the buyer is liable for condominium debts and municipal taxes: supported (verbatim).

**4 PASS.** `kas.py --project learning status`: items=880, described=281, embedded=281 (281 unique blobs for 282 lessons), transcribed 281/281, undescribed=0, unembedded=0, unverified_facts=0, lock=free. `gpu_queue.py --status` ran. In `C:\KAS-Corpus\learning` there is no gpu.hold, gpu.lock or gpu-queue.STOP (only gpu-*.log files and gpu-queue-restart.ps1).

## Summary
- Items 1, 3 and 4 PASS with numbers.
- Item 2 PASS with a caveat: only the total of 285 is recorded; there are no per-slug page counts in the repo.
- Nothing was written other than this file; there were no GPU or Ollama calls and kas.db was not opened.
