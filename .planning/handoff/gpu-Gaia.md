# Handoff: gpu-Gaia

Updated: 2026-11-29 15:05 · state: running (describe/embed held for verify) · last commit: 3b4760f fix(step5): gpu_queue re-embeds changed facts
Brief: `.planning/prompts/gpu-Gaia-brief.md`

## Progress

- [x] 01 S5-G1 gpu_queue.py lock + idle gate + batch loop (c910426); diarize/describe/embed stages + `--stages` (a1e6513); `python tests/test_gpu_queue.py` = 12 passed
- [x] 01 S5-G2 transcribe: `--status` transcribed=160 of 160 (manifest 160 rows at 15:05; media-Mila still adding, queue picks them up). Queue PID 3284 `--run --stages transcribe,diarize --idle-exit 240`; 120 s lock gap after each batch; `lessons.py search "plano de ação"` still prints `1.1 - O plano @00:00`
- [x] 02 S5-G3 diarize: diarized=12 of 12 at 113-125x; [SPEAKER_nn] tags in lesson.md via cmd_md
- [ ] 03 describe + embed: HELD (user chose B: verify-Vera writes kas/verify_facts.py). On supervisor go: add verify stage after each describe batch (same refs, <= 10 min GPU; re-embed changed facts with `reembed_facts`), restart with all stages + `--redo item:19`

## Next

1. New manifest rows: queue handles them. Wait for supervisor go on the verify stage
2. After drain: check `describe_course.py --stats --all` and `embed.py --query "desocupação" --k 5`

## Blockers

- none

## Notes for the next session

- Queue: `Start-Process python 'kas/gpu_queue.py','--run','--idle-exit','240'` (add `--redo item:19` only if the log has no `REDO item:19 exit 0`), stdout `gpu-queue.out.log`. Stop between batches: `C:\KAS-Corpus\learning\gpu-queue.STOP` (delete before restart).
- The lock is taken after the 5-min idle gate, so another lane can take it during the gate. If that keeps starving the queue: take the lock first, gate, release if the GPU is busy.
- Done-when for describe is now `describe_course.py --stats --all` (brief edited by supervisor).
- No pytest on Note5: `python tests/test_gpu_queue.py`.
- DCS4 work dir `\\DCS4\D$\KAS-Work\learning` is shared with label-Lara's transcribe-dcs4; the lock serialises it.
- Ollama tunnel for describe/embed: port 11436, opened/closed by gpu_queue itself.
