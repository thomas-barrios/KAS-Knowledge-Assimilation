# Handoff: gpu-Gaia

Updated: 2026-11-29 12:01 · state: running · last commit: bf0991b feat(step5): gpu_queue describe --parallel 1, --redo refs
Brief: `.planning/prompts/gpu-Gaia-brief.md`

## Progress

- [x] 01 S5-G1 gpu_queue.py lock + idle gate + batch loop (c910426); diarize/describe/embed stages + `--stages` (a1e6513); `python tests/test_gpu_queue.py` = 12 passed
- [ ] 01 S5-G2 transcribe all manifest ok rows: transcribed=15 of 87 (batch 1: 4 lessons, 52 min in 42 s, 83x). Queue PID 23696 `--run --redo item:19 --idle-exit 240`, all four stages (transcribe > diarize > describe > embed)
- [ ] 02 S5-G3 diarize turma38/39: stage built, runs once their transcripts exist (diarized=0 of 0 so far)
- [ ] 03 describe + embed: GO from supervisor (b720ecf); queue runs them only after transcribe/diarize drain, --parallel 1; item:19 redo + facts re-embed done once first

## Next

1. Watch `C:\KAS-Corpus\learning\gpu-queue.log` for `GPU START transcribe`; then `--status` until transcribed=N of N and manifest complete
2. After drain: check `describe_course.py --stats --all` and `embed.py --query "desocupação" --k 5`

## Blockers

- none (lock held by label-Lara for her round 2; supervisor asked her to release)

## Notes for the next session

- Queue: `Start-Process python 'kas/gpu_queue.py','--run','--stages','transcribe,diarize','--idle-exit','240'`, stdout `gpu-queue.out.log`. Stop between batches: `C:\KAS-Corpus\learning\gpu-queue.STOP` (delete before restart).
- The lock is taken after the 5-min idle gate, so another lane can take it during the gate. If that keeps starving the queue: take the lock first, gate, release if the GPU is busy.
- Done-when for describe is now `describe_course.py --stats --all` (brief edited by supervisor).
- No pytest on Note5: `python tests/test_gpu_queue.py`.
- DCS4 work dir `\\DCS4\D$\KAS-Work\learning` is shared with label-Lara's transcribe-dcs4; the lock serialises it.
- Ollama tunnel for describe/embed: port 11436, opened/closed by gpu_queue itself.
