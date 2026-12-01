# GPU under-use in KAS step 5: the 32b fact check runs partly on the CPU, so the 4090 waits about half the time

2026-12-01 · by Claude (KAS-supervisor-Sofia) · sources: 120 one-second `nvidia-smi` samples (09:29–09:31, verify stage), `ollama ps`, Windows CPU counter (3 samples), the user env `OLLAMA_NUM_PARALLEL`, and `C:\KAS-Corpus\learning\gpu-queue.log` from 06:00 to 09:30 (210 min). First write-up on this topic.

> **Conclusion:** The GPU shows ~49 % because, for 53 % of the run time (the 32b fact check), 8 % of the model's layers run on the CPU, and the GPU waits for them on every token. The layers spill because Ollama keeps 4 parallel slots of KV cache (`OLLAMA_NUM_PARALLEL=4`) while the queue sends one request at a time. The 14b describe stage (33 % of the time) runs fully on the GPU.

## Headline

- **GPU utilisation 49 % mean (median 48, p10 44, p90 50) over 120 one-second samples** during the 32b verify; never below 20 %. It is steady, not bursty: the GPU is throttled by a constant wait, not by idle gaps.
- **Power 216 W mean (max 356 W of 450 W), SM clock 2652 MHz, 65 °C, fan 53 %**: the card runs at full clock but only half loaded, hence the quiet fan.
- **`ollama ps`: qwen3:32b, 25 GB, `8%/92% CPU/GPU`, context 4096**; VRAM 23.4 of 24 GB. CPU load 62–67 % (3 samples): the CPU part of the model.
- **`OLLAMA_NUM_PARALLEL=4`** (DCS4 user env), but the queue sends **one request at a time** (`--parallel 1`, one verify group at a time). Three of the four KV slots are reserved but unused, and that reserve is what pushes 8 % of the 32b off the GPU.
- **Time split since 06:00 (210 min): verify 112 min (53 %), describe 68 min (33 %), embed 1 min, the rest ≈ 14 %**: the stage still running at the cut-off plus seconds of gate and DB work. No long CPU-side gaps between requests.
- **Describe (14b) runs at 79–98 % GPU, ~355 W** (5 samples, 2026-11-30 23:53): it is not the problem.
- **Last night's finding is confirmed:** the 32b still spills 8 % at 4 slots (same `ollama ps` split as at 22:29). The model swap per batch is now ~20 s (load_s 20–21 in each GPU END verify line since 05:55), i.e. under 1 % of a batch.

## Evidence

| Measure | Value | Count / source |
| --- | --- | --- |
| GPU util, verify (32b) | mean 49 %, median 48 %, p10 44 %, p90 50 % | 120 × 1 s samples, 09:29–09:31 |
| Power, verify | mean 216 W, max 356 W | same samples |
| SM clock / temp / fan | 2652 MHz / 65 °C / 53 % | same samples |
| VRAM | 23,448 MiB of 24,564 | same samples |
| 32b placement | 8 % CPU / 92 % GPU, ctx 4096, 25 GB | `ollama ps` at 09:31 |
| GPU util, describe (14b) | 79–98 % (~355 W), 100 % GPU | 5 samples, 11-30 23:53, `ollama ps` |
| CPU load (llama-server) | 62–67 % | 3 × 2 s Windows counter samples |
| Ollama slots | `OLLAMA_NUM_PARALLEL=4` | DCS4 user env |
| Requests in flight from the queue | 1 | `--parallel 1`, verify groups run one by one |

| Stage, 06:00–09:30 | Minutes | Share |
| --- | --- | --- |
| verify (32b, incl. pass 2: 10 min) | 112 | 53 % |
| describe (14b) | 68 | 33 % |
| embed-redo | 1 | 0 % |
| other (running stage at cut-off, gates, DB) | ~29 | ~14 % |

## Options

| Option | Expected gain | Cost / risk |
| --- | --- | --- |
| (a) Leave it until step 5 ends (~76 lessons left at 08:28 → GPU free ~12:00–13:00) | none | none |
| (b) Restart Ollama with `OLLAMA_NUM_PARALLEL=1` (script already written; the user runs it at a batch boundary) | 32b fully on the GPU; verify likely 1.5–2× faster (estimate, not measured), so the remaining ~2.5–3 h drops by ~45–75 min | ~5 min stop; changes the shared server GTM uses (GTM should agree); the permission check blocked it from a lane last night, so the user must run it |
| (c) Send 2–4 verify requests at once (use the 4 slots) | throughput up only if the model fits; today it doesn't | more KV per request makes the spill worse: not recommended |
| (d) Overlap CPU prep with GPU work | ≤ a few % | the CPU-side gaps are seconds per batch: not worth it |
| (e) A smaller 32b quantisation or the 14b for the check | faster | changes the model and the verdicts the user chose (32b + guard): not without the user's decision |

**Recommendation: (a) for today.** Step 5 has ~2.5–3 h left; (b) saves at most about an hour and needs the user's own command plus GTM's agreement on a shared setting, and the user said "skip it" at 00:3x. Set (b) as the standing config before step 7's shared GPU queue and GTM's own runs, when it pays back every day.

Revised 2026-12-01: not a standing setting. GTM (via SPOC) runs 4 concurrent requests on qwen3:14b, which fits fully on the 4090 with 4 slots; at 1 slot GTM's run would be ~2–3× slower (GTM's estimate, not measured here). So the slot count is per run: 1 slot while KAS runs the 32b check, 4 slots for GTM's 14b runs, with an Ollama restart at each GPU handover. Step 7's shared queue must plan for that restart.

## Method

GPU sampled with `nvidia-smi --query-gpu=... -lms 1000` for 120 s while the queue ran a verify batch (32b loaded); describe figures come from 5 samples taken last night during a 14b batch. Stage times are the sums of `GPU END <stage> ... in <N>s` lines in the queue log between 06:00 and 09:30. CPU load from `\Processor(_Total)\% Processor Time`.

## Caveats

- The describe stage was not re-sampled this morning; its 79–98 % rests on 5 samples from last night under the same settings.
- The 1.5–2× gain for (b) is an estimate from llama.cpp's behaviour with partial offload, not a measurement on this box.
- "Requests in flight = 1" comes from the queue's own design (`--parallel 1`, sequential verify groups), not from an Ollama request counter.
- The ~14 % "other" share includes the verify stage still running at the cut-off, so the real idle share is lower.

## Sources

- `C:\KAS-Corpus\learning\gpu-queue.log`, `gpu-queue.out.log` (2026-12-01 06:00–09:31)
- `nvidia-smi` samples (scratchpad `gpu-verify.csv`, 120 rows), `ollama ps`, Windows CPU counter, DCS4 user env
- Earlier context: supervisor log 2026-11-30 22:29 (ctx 4096 fix, 32b 92 % GPU) and 23:58 (1-slot restart decision, later dropped)

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-12-01 10:05 | Claude (KAS-supervisor-Sofia) | Recommendation revised: 1 Ollama slot is per run (KAS 32b), not standing; GTM needs 4 slots for its 14b runs; restart at handover |
| v01 | 2026-12-01 09:55 | Claude (KAS-supervisor-Sofia) | Created: GPU under-use analysis for step 5, options and recommendation |
