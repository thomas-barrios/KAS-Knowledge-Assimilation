# Handoff: gpu-Gaia

Updated: 2026-11-29 11:55 · state: running (waiting on gpu.lock) · last commit: a1e6513 feat(step5): gpu_queue diarize, describe, embed stages; --stages; tests
Brief: `.planning/prompts/gpu-Gaia-brief.md`

## Progress

- [x] 01 S5-G1 gpu_queue.py lock + idle gate + batch loop (c910426); diarize/describe/embed stages + `--stages` (a1e6513); `python tests/test_gpu_queue.py` = 12 passed
- [ ] 01 S5-G2 transcribe all manifest ok rows: `--status` transcribed=11 of 62, 51 pending. Queue PID 11256 waiting: label-Lara held gpu.lock at 11:37 (pid 17852), 11:43 (22908), now pid 9844; gate passed twice, lock sniped both times
- [ ] 02 S5-G3 diarize turma38/39: stage built, runs once their transcripts exist (diarized=0 of 0 so far)
- [ ] 03 describe + embed: HELD by supervisor until Lara's round 2 (grounding fix + `describe_course.py --all`)

## Next

1. Watch `C:\KAS-Corpus\learning\gpu-queue.log` for `GPU START transcribe`; then `--status` until transcribed=N of N and manifest complete
2. On supervisor GO for plan 03: create `gpu-queue.STOP`, wait for exit, delete it, restart without `--stages`

## Blockers

- none (lock held by label-Lara for her round 2; supervisor asked her to release)

## Notes for the next session

- Queue: `Start-Process python 'kas/gpu_queue.py','--run','--stages','transcribe,diarize','--idle-exit','240'`, stdout `gpu-queue.out.log`. Stop between batches: `C:\KAS-Corpus\learning\gpu-queue.STOP` (delete before restart).
- The lock is taken after the 5-min idle gate, so another lane can take it during the gate. If that keeps starving the queue: take the lock first, gate, release if the GPU is busy.
- Done-when for describe is now `describe_course.py --stats --all` (brief edited by supervisor).
- No pytest on Note5: `python tests/test_gpu_queue.py`.
- DCS4 work dir `\\DCS4\D$\KAS-Work\learning` is shared with label-Lara's transcribe-dcs4; the lock serialises it.
- Ollama tunnel for describe/embed: port 11436, opened/closed by gpu_queue itself.
