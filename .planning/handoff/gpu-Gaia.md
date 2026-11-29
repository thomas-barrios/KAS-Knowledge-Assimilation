# Handoff: gpu-Gaia

Updated: 2026-11-29 14:18 · state: running (describe/embed held) · last commit: 6229858 feat(step5): gpu_queue batch cap = ~10 min GPU
Brief: `.planning/prompts/gpu-Gaia-brief.md`

## Progress

- [x] 01 S5-G1 gpu_queue.py lock + idle gate + batch loop (c910426); diarize/describe/embed stages + `--stages` (a1e6513); `python tests/test_gpu_queue.py` = 12 passed
- [ ] 01 S5-G2 transcribe: transcribed=159 of 159 (manifest still growing; media-Mila). Queue PID 17116 `--run --stages transcribe,diarize --idle-exit 240`
- [ ] 02 S5-G3 diarize turma38/39: diarized=6 of 11 at 113-118x; [SPEAKER_nn] tags in lesson.md via cmd_md
- [ ] 03 describe + embed: HELD (user chose B: verify-Vera writes kas/verify_facts.py). On supervisor go: add a verify stage after each describe batch (same refs, <= 10 min GPU), then restart with all stages + `--redo item:19`

## Next

1. Watch `C:\KAS-Corpus\learning\gpu-queue.log` for `GPU START transcribe`; then `--status` until transcribed=N of N and manifest complete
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
