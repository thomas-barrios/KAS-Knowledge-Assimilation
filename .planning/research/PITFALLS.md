# Pitfalls Research

**Domain:** Local-first knowledge assimilation engine: course-platform video ingestion (Curseduca / Bunny Stream HLS, browser-session reuse) -> faster-whisper large-v3 (PT/EN) -> pyannote diarization -> LLM fact extraction with timestamp citations -> bge-m3 + SQLite FTS5 -> CLI/MCP; GPU work dispatched from a GPU-less Windows laptop (Note5) to a Windows RTX 4090 box (DCS4)
**Researched:** 2026-11-28
**Confidence:** MEDIUM overall. Findings tagged `[GTM]` are proven in the project's own history (PLAN.md section 2). Findings tagged `[WEB]` were cross-checked by web search only (tier MEDIUM at best, per the confidence seam). Findings tagged `[EXP]` come from domain experience and are marked "verify in phase" where cheap to test. Nothing here was verified against live Curseduca endpoints.

Phase numbers follow PLAN.md section 6 (0 Scaffold, 1 Core, 2 Media, 3 Curseduca, 4 Label+search+access, 5 GPU queue, 6 Full course).

---

## Roadmap-Level Findings (read first)

Three things in the current phase plan are themselves pitfalls:

1. **Phase 2 cannot be verified without remote GPU, but the GPU queue is Phase 5.** Note5 has no GPU, and Phase 2's "done when" (a local MP4 -> transcript + FTS hit) needs faster-whisper on DCS4. Phases 2-4 will therefore be driven by ad-hoc ssh/copy, which is exactly how KAS collides with GTM's live GPU runs on DCS4. Pull a **minimal dispatch + lock** (job spec, inbox/outbox, one-at-a-time guard, foreign-GPU-process check) into Phase 2; Phase 5 then generalizes it for multiple corpora.
2. **Citation integrity is the Core Value but is only addressed in Phase 4.** Citation drift is decided by decisions made in Phases 2-3 (timestamp units, segment IDs, transcript versioning, audio/video offset). Make "segment-addressable transcripts + versioned stage outputs" a Phase 1/2 exit criterion, and add a citation verifier in Phase 4 that is a hard gate, not a report.
3. **The critical path of the full course is download + session lifetime, not GPU.** 30 h of audio is ~30 GPU-minutes; 40-50 GB of paced (1-2 concurrent, with pauses) downloads is hours-to-days on a laptop that sleeps and a token that expires. Phase 3 must be built for resumability, token expiry, and sleep survival before Phase 6 scales it.

---

## Critical Pitfalls

### Pitfall 1: Citation drift - facts point at the wrong second, frame, or transcript version

**What goes wrong:**
`{text, src, t, frame?}` looks right in demos, but `t` is off by seconds to minutes, the `frame` shows a different slide than the fact describes, or a re-transcription silently invalidates every stored `t`. `cite` then returns confident, wrong evidence - the one failure that breaks the Core Value.

**Why it happens:**
- The LLM is asked to emit `t` itself. It guesses, rounds to chunk starts, or copies the first timestamp in the window. `[EXP]`
- Facts are extracted from a chunk/lesson blob, and `t` is assigned from the chunk start, not the statement.
- Whisper segment/word timestamps are approximate (cross-attention DTW) and errors in one 30 s window can carry into the next; long files (multi-hour immersions) are the worst case. `[WEB]`
- Timeline mismatch between artifacts: Opus audio extracted from an HLS-sourced MP4 whose audio stream `start_time` differs from video `start_time`; ffmpeg re-muxing resets or drops stream offsets; variable-frame-rate sources make "frame N / fps" wrong. Frames named by sequence number instead of the real `pts_time`. `[EXP]` (verify in phase with a clap/beep test file)
- Transcript is regenerated (new model, new params, VAD change) and old facts keep pointing at the old segmentation.
- A frame is "the nearest scene-change frame", but the instructor speaks about a slide several seconds before/after it appears.

**How to avoid:**
- **The LLM never outputs timestamps.** Feed it transcript segments with stable IDs (`[S0123] text`); it returns `{text, quote, seg_ids}`. The system resolves `t` from `segments.start_ms`. Store `src` as `(item_id, transcript_id, seg_id, start_ms, end_ms)`, integer milliseconds, rendered to `mm:ss` only at the edge.
- **Mechanical verifier (hard gate):** every fact must carry a verbatim `quote`; after Unicode normalization (NFC, casefold, strip punctuation) the quote must be a substring of the cited segment range. Facts that fail are stored as `rejected`, never served by `facts`/`cite`.
- **Version every stage output** by `(input sha256, stage, params hash)`. Facts reference `transcript_id`; re-transcribing creates a new transcript and marks dependent facts `stale`, never overwrites in place.
- **Frames: define the rule once.** Frame index uses true `pts_time` parsed from ffmpeg `showinfo` (with passthrough frame timing), not computed from index/fps. A fact's `frame` = latest frame with `pts <= fact.start + tolerance`, and only if within N seconds; otherwise `frame = null`. Never fabricate a frame.
- **Offset test fixture:** a 60 s synthetic MP4 with a beep + flash every 10 s and a deliberate 0.5 s audio start offset; assert transcript/frames/`cite` all agree within a stated tolerance (e.g. 1.0 s). Run it in CI on Note5 and on DCS4.
- **Golden citation set:** hand-verify ~25 facts from Module 01 (play the video at `@mm:ss`) before Phase 6; re-run after any pipeline change.

**Warning signs:**
- `t` values cluster on multiples of chunk size or equal the chunk start.
- Quote-substring verifier rejects more than ~5% of facts (prompt problem) or approximately 0% (verifier too lax - test it with a planted bad fact).
- Spot check: playing `@mm:ss` lands before the described statement or on a different slide.
- Facts exist whose `transcript_id` is not the active transcript.

**Phase to address:** Phase 1 (segment/version schema), Phase 2 (offset fixture, frame `pts_time`), Phase 4 (LLM contract + verifier gate). Revisit before Phase 6.

---

### Pitfall 2: Fabricated or garbled legal/numeric facts (Brazilian auction law, taxes, ROI figures)

**What goes wrong:**
The `course-auction` schema asks for `legal_refs` (law, article, court) and `figures_formulas` (taxes, costs, ROI). Whisper mishears numbers and statute IDs ("nove cinco um quatro" vs "9.514"), the LLM "completes" article numbers from its training data, and the CIM project then acts on a wrong law number or percentage while the fact carries a valid-looking `@mm:ss`.

**Why it happens:**
Large-v3 is wrong on names/numbers more than on plain words (GTM measured 6-18% wrong PT words on turbo; large-v3 is better but not immune) `[GTM]`. PT numbers appear as words, with `.` thousands and `,` decimals. A 14B local model (qwen3:14b) normalizes confidently. The facts are also the *instructor's claims*, which may be outdated (laws change) or wrong.

**How to avoid:**
- Same `quote` + substring gate as Pitfall 1, plus a **numeric-grounding check**: every digit/number token in `text` must appear (after PT number normalization) in `quote`. Otherwise `confidence = low`, flag for review.
- `legal_refs` entries store `as_spoken` (verbatim) and `normalized` separately; never present `normalized` without `as_spoken`.
- Facts carry provenance `claim_by: instructor`, lesson date/version; `facts` output labels them "per course material", not "law".
- Domain glossary (statute names, "alienação fiduciária", "leilão extrajudicial", etc.) passed to Whisper via `initial_prompt` only if testing shows gain (it can also induce hallucination - A/B on Module 01).
- Human review queue for all `legal_refs` + `figures_formulas` with `confidence < high` before Phase 6 sign-off (a bounded list, not the full corpus).

**Warning signs:** same law cited with different numbers across lessons; figures that differ from the transcript when you read it; many facts with numbers absent from their quote.

**Phase to address:** Phase 4 (schema + verifier), Phase 6 (review queue before sign-off).

---

### Pitfall 3: Whisper failure modes - wrong language, silence hallucinations, repetition loops, long-file drift

**What goes wrong:**
- Language auto-detect runs on the opening window only; an intro jingle, silence, or an English sentence misdetects the whole file and produces an unusable transcript (the inverse of the known rule: forcing `pt` translates English `[GTM]`).
- Silence/music yields stock hallucinations (PT classics: "Legendas pela comunidade Amara.org", "Obrigado por assistir") and repetition loops that desync timestamps for the rest of the file. `[WEB]` (`condition_on_previous_text=True` default makes loops contagious; disabling trades cross-window consistency for loop resistance; VAD reduces hallucination.)
- Multi-hour immersions: one failed window poisons later windows; a crash at hour 3 loses everything if output is written only at the end.
- Batched inference (batch 8, as in GTM) uses VAD-chunked windows and behaves differently on timestamps/context than sequential mode - results are not interchangeable between modes. `[EXP]`

**How to avoid:**
- Record `language`, `language_probability`, and detection method per transcript. Constrain candidates to `{pt, en}` and detect over several windows rather than only the first 30 s (recent faster-whisper exposes multi-segment language detection; check the installed version's signature before relying on it). Low probability or disagreement between windows -> flag the item, do not auto-continue to labeling.
- Keep GTM's repeat-segment flagging `[GTM]`; add `compression_ratio`/`no_speech_prob` per segment into the DB, and a post-filter for known hallucination phrases that only flags (never deletes) segments.
- For files > ~30 min: VAD on; evaluate `condition_on_previous_text=False`; chunk at VAD-safe boundaries and **checkpoint segments to disk as produced** (JSONL append, `.tmp` -> replace at completion) so a crash resumes from the last segment, not zero.
- Store transcription params (model, compute_type, vad params, batch size, faster-whisper + ctranslate2 versions) in the transcript record; changing them = new transcript version (Pitfall 1).

**Warning signs:** a transcript whose language differs from lesson siblings; segments with identical text > 3x in a row; text during a known-silent stretch; transcript duration much shorter than media duration; last segment `end` << ffprobe duration.

**Phase to address:** Phase 2 (all), with the multi-hour immersion test in Phase 2 using a synthetic long file, not first discovered in Phase 6.

---

### Pitfall 4: CUDA/cuDNN/DLL version drift on Windows (faster-whisper, pyannote, torch in one environment)

**What goes wrong:**
`Could not locate cudnn_ops64_9.dll` / `cublas64_12.dll` errors, silent CPU fallback (transcription 20-60x slower, job "works"), or a `pip install -U` that changes ctranslate2 and breaks a previously working GPU stack - including GTM's live environment on DCS4.

**Why it happens:**
- ctranslate2 >= 4.5 targets CUDA 12 + cuDNN 9; ctranslate2 4.4 targets CUDA 12 + cuDNN 8; older (3.24) targets CUDA 11. Upgrading faster-whisper can pull a newer ctranslate2 that no longer matches the installed cuDNN. `[WEB]` (faster-whisper PyPI page; CTranslate2/faster-whisper issues; MEDIUM)
- torch (needed by pyannote) bundles its own CUDA/cuDNN runtime; two copies of cuDNN in one process/venv conflict, and the DLL that gets loaded depends on search order. Python >= 3.8 on Windows does not use `PATH` for DLL dependency resolution of extension modules, so "it's on PATH" does not help; `os.add_dll_directory` (or pip-installed `nvidia-*-cu12` wheels) is required. `[EXP]` + `[WEB]`
- Note5 runs Python 3.13; wheel availability for ctranslate2/torch/torchcodec on 3.13 is not guaranteed to match DCS4's working versions. `[EXP]` (verify)
- The working GTM environment exists on DCS4 and is live. Any experiment there risks breaking runs in progress.

**How to avoid:**
- **Split environments by role:** `kas-client` (Note5: ffmpeg orchestration, SQLite, connectors, MCP; **no torch, no ctranslate2**) and `kas-gpu-worker` (DCS4: faster-whisper, pyannote, embeddings client). Note5 never needs CUDA.
- Create the KAS worker venv on DCS4 as a **new** venv from GTM's `pip freeze` (do not touch GTM's venv); lock with `uv.lock`/hashes; record `nvidia-smi`, driver, `ctranslate2.get_supported_compute_types("cuda")`, torch/ctranslate2/faster-whisper versions in a `kas doctor --gpu` output saved with every transcript.
- **Fail closed on CPU fallback:** the worker asserts `device == "cuda"` and a GPU compute type at startup and aborts the job if not; never default to `device="auto"`.
- Do not use torch and ctranslate2 from the same cuDNN directory assumptions; test `import torch; import ctranslate2` in both orders and run one tiny transcribe + one tiny diarize in a single process.
- Never run `pip install -U` in an env that serves live runs; upgrades happen in a throwaway venv, with the smoke test (Pitfall 1 fixture) as the gate.

**Warning signs:** transcription RTF is nowhere near ~64x on 4090 (GTM benchmark); `nvidia-smi` shows no process memory during "GPU" job; import-order-dependent crashes; DLL errors appearing only when launched from Task Scheduler/ssh (different PATH/session) but not from an interactive shell.

**Phase to address:** Phase 2 (worker env, doctor, fail-closed), Phase 5 (reuse by multiple corpora).

---

### Pitfall 5: Colliding with GTM's live GPU/disk work on DCS4 (queue exists only on paper)

**What goes wrong:**
KAS runs a transcribe or Ollama embed on DCS4 while GTM's transcribe/describe runs are live. Two heavy jobs share the 4090: GTM measured 0.81x throughput for long-document labeling when sharing `[GTM]`; VRAM overcommit makes one OOM; Ollama keeps `qwen3:14b` resident (`keep_alive`) so a KAS job loads on top; the resident pyannote `--watch` worker holds VRAM indefinitely.

**Why it happens:**
The "one heavy GPU job at a time" rule is enforced by KAS's own queue (Phase 5), which cannot see GTM's processes. Early phases bypass the queue entirely.

**How to avoid:**
- Phase 2 minimal guard: before starting, query `nvidia-smi --query-compute-apps` and refuse to start if any foreign compute process holds > X GB or utilization > Y%, unless the user explicitly overrides. Also respect a shared lock file; do not modify GTM code to honor it - only check GTM-visible signals (processes, VRAM).
- Explicit model lifecycle: unload Ollama models (`keep_alive: 0`) when KAS finishes a labeling/embedding batch; document that the diarize worker is stopped (or idle-timeout) when KAS needs VRAM for transcription.
- Treat GPU embed (bge-m3 via Ollama) and LLM labeling as heavy jobs in the same queue as transcribe/diarize.
- Disk: KAS writes nothing under GTM's `D:\Projects\GTM-Strategy-Execution` or `C:\InfonovaRepo`; worker scratch dir is KAS-owned (and cleaned).

**Warning signs:** GTM run throughput drops when KAS runs; CUDA OOM or Ollama "model failed to load"; two models resident per `ollama ps`.

**Phase to address:** Phase 2 (guard), Phase 5 (full queue, preemption policy, cross-corpus).

---

### Pitfall 6: Remote dispatch Windows -> Windows - sessions die, paths differ, state diverges

**What goes wrong:**
- A job started via ssh dies when the session ends (child tied to the session's job object) or when Note5 sleeps/closes its lid; DCS4 reboots for Windows Update mid-run.
- Paths in job specs are Note5 paths (`C:\KAS\...`) that don't exist on DCS4; or specs hardcode DCS4 paths, violating "no hardcoded machine paths".
- Results are copied half-written and ingested; a retried job duplicates results.
- Two writers: DCS4 workers open `kas.db` over SMB. SQLite WAL does not work reliably over network filesystems and SMB locking is not trustworthy. `[EXP]` (SQLite documents that WAL requires shared memory on the same host.)
- Heartbeats compared across machines with skewed wall clocks mark healthy jobs dead (or dead jobs healthy).
- Code skew: Note5 client and DCS4 worker disagree on job/result schema after one is updated.
- Quoting/shell hell: Windows OpenSSH default shell is cmd.exe; PowerShell/Git Bash quoting for paths with spaces/accents breaks commands.

**How to avoid:**
- **Pull-based worker, not ssh-run-and-wait:** a resident worker on DCS4 (matches GTM's proven `--watch` pattern `[GTM]`), started by Task Scheduler at boot/logon, watches an inbox, runs one job at a time, writes to an outbox. Note5 only drops specs and polls.
- **Only Note5 writes `kas.db`.** Workers return result files (JSON + artifacts) with a manifest of SHA-256s; Note5 verifies, then ingests transactionally.
- **Content-addressed, path-free job specs:** inputs identified by SHA-256 and sent as files into a worker scratch dir; outputs named by `job_id = hash(input sha, stage, params hash)`, so a retry overwrites deterministically (idempotent).
- **Send audio, not video:** Opus 16 kHz mono is ~14 MB/h `[GTM]` -> ~30 h ~ 0.5 GB vs 40-50 GB of video. Extract audio and keyframes on Note5 with CPU ffmpeg; never ship video to DCS4.
- Transfer = copy to `.tmp`, verify SHA-256, `os.replace` into inbox/outbox. Heartbeats use a worker-side monotonic counter + the receiver's own clock for staleness, not cross-machine timestamps.
- Job/result `schema_version` and worker code hash/version in every result; Note5 refuses results from incompatible workers. Deploy the worker as an installed package/wheel, not by importing from a share.
- Keep Note5 awake during active runs (`SetThreadExecutionState`/`powercfg` request) or make Note5 only enqueue and tolerate its absence (pull model does this naturally).

**Warning signs:** jobs "lost" after lid-close; duplicate transcript items for the same audio sha; `database is locked` on a shared path; results whose `schema_version` is unknown.

**Phase to address:** Phase 2 (minimal dispatch contract, single-writer rule), Phase 5 (queue, retries, multi-corpus).

---

### Pitfall 7: Session-token handling - expiry, leakage in logs/URLs, and unreadable browser stores

**What goes wrong:**
- Token (bearer + api key from localStorage) expires mid-run; connector loops on 401/403 or, worse, partially writes lessons.
- Tokens and **signed URLs** leak: HTTP library debug logs, exception tracebacks with request headers, ffmpeg/yt-dlp stderr (ffmpeg prints the full input URL including `?token=...&expires=...`), Playwright traces/HAR, shell history, `.planning` notes, screenshots.
- Signed URLs are stored in the DB and re-used later: they are expired (Bunny CDN tokens carry an `expires` unix timestamp; Bunny also supports IP-bound tokens, so a URL signed for Note5 fails from DCS4). `[WEB]` (docs.bunny.net; HIGH for token params, but whether this tenant enables token auth/IP lock is unknown)
- Reading tokens straight from the browser profile: Chromium locks LevelDB while the browser runs (Windows file locking), and cookie/secret stores use app-bound encryption in recent Chrome, so "just read the profile" is brittle and verges on credential-extraction tooling. `[EXP]` (verify)
- CDN 403 mistaken for token expiry (or vice versa): HLS segment hosts may require a `Referer`/Origin header (Bunny supports allowed-referrer rules). `[EXP]`

**How to avoid:**
- Token intake is a deliberate, user-driven step: user exports/pastes the bearer + api key into `<secrets>\.env.curseduca` (outside every repo/corpus; created with user-only ACL); missing file = clear error naming the path, never a prompt (project rule). Do not attempt browser-store decryption.
- Central `redact()` applied to **all** log sinks and subprocess output: strip `Authorization`, api key, `token=`, `expires=`, signature query params. Run ffmpeg with `-loglevel error` and capture stderr through the redactor; never `-report`. A CI test greps logs from a fake-token run for the token string.
- **Never persist signed URLs.** Persist `lesson_uuid`, `videoId`; fetch `player.curseduca.pro/videos/<id>` metadata immediately before each download, use the URL, discard it.
- Classify responses explicitly: `401` = session expired -> stop cleanly, mark run `needs_auth`, exit non-zero with the resume command; `403` from CDN = referer/IP/expired URL -> refresh metadata once, retry once, then stop; `429`/`5xx` = backoff. No unbounded retry loops (also protects the account).
- Token freshness preflight at run start (one cheap authenticated call); re-check on each lesson boundary.
- Keep Playwright/HAR captures out of the repo; if used for discovery, store under a gitignored scratch dir and delete after.

**Warning signs:** run logs contain `Bearer`, `token=`, `x-api-key`; the DB contains `https://` URLs with query strings; runs end with 403s after hours but 200s on restart.

**Phase to address:** Phase 3 (all); logging redaction scaffold in Phase 0/1 so it exists before the connector.

---

### Pitfall 8: Disk exhaustion - 40-50 GB of kept video on 85 GB free, with hidden multipliers

**What goes wrong:**
Run fills C: mid-course; downloads leave truncated files; SQLite can't write (`disk full` corrupts nothing but stops everything); Windows itself degrades (updates, pagefile, hibernation file) when free space drops below roughly 10-15 GB. `[EXP]`

**Why it happens (the hidden multipliers):**
- **Double storage:** video is staged in `raw\curseduca\` *and* copied into the SHA-256 `repo\` blob store *and* maybe a `media\` working copy -> 2-3x of 40-50 GB. This alone overflows 85 GB.
- `.part` files from failed/aborted downloads; HLS temp segments; ffmpeg intermediate files; frames for multi-hour screen-share immersions (scene-change at `0.12` can fire constantly on webcam/screen noise -> tens of thousands of JPEGs); `scene > 0.12` was tuned on GTM's content, not course slides. `[GTM]`+`[EXP]`
- Preflight only at start: the total isn't reserved, and other processes consume space meanwhile.
- Free-space check on the wrong volume (corpus root override or a different drive), or checking `shutil.disk_usage` of the install drive instead of the target.
- SQLite `VACUUM` needs up to ~2x DB size free; WAL can grow; Windows Defender / Search indexer / OneDrive on the corpus folder add CPU/IO (and OneDrive would try to sync 50 GB).
- HF model caches, pip caches, ollama models on the same drive.

**How to avoid:**
- **Single physical copy of video:** move (not copy) the verified download into the blob repo and have other locations reference it by `sha256` (or NTFS hardlinks on the same volume). Codify "no file exists twice" and test it with a disk-usage assertion on the Module 01 run.
- Per-corpus `video_policy` in `corpora/learning.yaml`: `keep` (default per user decision), `relocate:<path>`, `drop_after_verify`. Make the "Revisit if disk runs short" decision trigger automatic: stop the run (not fail it) when free space on the **target volume** < a configured reserve (e.g. 20 GB), with a message suggesting relocate.
- Preflight computes `sum(remaining sizes) * 1.1 + reserve` from the metadata `size` fields (known before download) against the target volume; re-check before each lesson, not once.
- Frame cap per hour (`max_frames_per_hour`) plus min-gap between scene frames; report frame counts in the lesson summary.
- Download to `<name>.part`, verify size (`Content-Length`/metadata `size`) and `ffprobe` duration, then `os.replace`. Janitor deletes only KAS-owned `.part` older than N hours (guard: names the exact pattern).
- Put corpus root and scratch outside OneDrive; add Defender and Search-indexer exclusions for the corpus root (document as a manual step; do not script security-setting changes).
- No torch/HF caches on Note5 (client env is slim; Pitfall 4).

**Warning signs:** `C:` free space dropping faster than cumulative downloaded bytes; repo size ~ 2x raw size; frame count per lesson in the thousands.

**Phase to address:** Phase 1 (single-copy blob repo semantics, preflight helper), Phase 3 (download preflight/reserve), Phase 6 (re-check before scale).

---

### Pitfall 9: Idempotency that skips instead of versions ("reruns never duplicate or lose work" breaks silently)

**What goes wrong:**
"Skip if output exists" makes reruns after a parameter/model/prompt change no-ops (stale outputs kept), or reruns regenerate and *duplicate* facts/items because LLM output is nondeterministic and the dedup key is the fact text. Platform-side changes (instructor replaces a video, same lesson UUID, new `videoId`) are missed or double-registered.

**Why it happens:**
Idempotency keyed on file existence or lesson title. Facts are generated text, not content-addressed data. Cursor-based incrementality (from GTM's API connectors) doesn't model "source item changed."

**How to avoid:**
- Key every stage by `(input sha256, stage, stage_version, params hash)`; stage outputs are immutable rows with an `active` pointer. Reruns with identical key = no-op; different key = new version, old one `superseded`, not deleted.
- Lessons keyed by platform UUID; video change detected via `videoId`/size/duration; replaced video = new media item, old transcript/facts flagged `superseded`.
- Labeling is a **run** (`label_run_id`: schema version, model, prompt hash, temperature) with facts belonging to a run; `facts` serves the active run only. Don't merge facts across runs by text similarity.
- Test: run Module 01 twice -> item/fact/chunk counts identical; change one param -> new versions appear, counts of active rows unchanged.

**Warning signs:** fact counts grow on rerun; `kas verify` clean but a re-labeled lesson still shows old facts; transcript timestamps unchanged after switching model.

**Phase to address:** Phase 1 (versioned-stage schema), Phase 4 (label runs).

---

### Pitfall 10: Tautological verification - "registry counts match the courses page" proves nothing

**What goes wrong:**
Phase 6 "done" is registry count == courses page count, but both are derived from the same platform API/lesson tree, so missing lessons (text-only, quiz, external embed, no `videoId`, second video per lesson) or hidden courses (class 43) pass undetected - or the opposite: allowlist mistakes ingest courses the user doesn't see. Complementary materials (PDFs, Google Drive links) are silently ignored.

**How to avoid:**
- Allowlist built from the **courses page the user sees** (stored in `corpora/learning.yaml` with IDs), not from the platform content list; log skipped-by-policy courses explicitly.
- Independent check: expected counts captured from the rendered UI (module/lesson counts as displayed, ~149 lessons) vs registry; and a per-lesson state machine with terminal states `processed | no_video | external_video | skipped_policy | failed` so every lesson ends somewhere visible. `no_video` is a result, not an error.
- Verify pass checks: file hash matches, ffprobe duration vs metadata duration (+/- ~2 s), transcript coverage (last segment end vs duration), frame index present, items registered, facts verified.
- Decide explicitly (open decision 4 in PLAN.md) whether Google Drive links/complementaries are in scope; record in corpus yaml.

**Warning signs:** a lesson count that matches but total video duration is below the platform sum; many lessons in "processed" with zero facts.

**Phase to address:** Phase 3 (lesson state machine, allowlist), Phase 6 (independent verify).

---

### Pitfall 11: Windows path, encoding, and filename traps

**What goes wrong:**
- Lesson/module titles used in paths: illegal characters (`: ? " < > | / \ *`), trailing dots/spaces, reserved names, accents (NFC vs NFD), case-insensitive collisions ("Aula 1"/"aula 1"), and `MAX_PATH` (260) failures through `\\?\`-unaware tools such as some ffmpeg builds and Explorer. `[EXP]`
- Text I/O defaults to the locale code page (cp1252) in Python < 3.15: Portuguese text round-trips corrupt (`ã` -> `?` or a `UnicodeEncodeError` in the logger/console). `.env`/YAML saved by Notepad with BOM breaks the first key (`\ufeffKEY`). CRLF/LF mismatch in YAML, hashes of text files, and `index.json`. `[EXP]`
- `os.replace` / delete fails with `PermissionError` (WinError 5/32) when Defender, the search indexer, an orphaned ffmpeg, or the MCP server holds the file; lock files left by crashed runs block later runs; `Popen`ed children outlive the parent and keep file locks; `signal`-based graceful shutdown mostly doesn't exist on Windows. `[EXP]`
- `multiprocessing` on Windows uses spawn (needs `if __name__ == "__main__"`, re-imports modules); GTM scripts written for DCS4 may assume `D:\` paths, a specific ffmpeg flag set (`-vsync` was removed in newer ffmpeg in favor of `-fps_mode`; Note5 has ffmpeg 9), Ollama on localhost, and GPU presence.

**How to avoid:**
- Paths are built from stable IDs and sequence numbers (`learning\media\m03\l007_ab12cd34\`), never titles; titles live only in the DB. A `safe_name()` helper (NFC, strip illegal chars, cap length) for the rare human-readable aliases.
- Enable and test Windows long paths on both machines; keep corpus roots short (`C:\KAS`); wrap file ops in a helper that applies the `\\?\` prefix where needed; assert max generated path length in a test.
- Repo-wide rules enforced by lint/test: every `open()` passes `encoding="utf-8"` (with `utf-8-sig` for reading user-edited files), `newline=""` or explicit, `PYTHONUTF8=1` set by the `kas` entry point and by the worker launcher, console output through UTF-8 stream.
- `replace_with_retry()` (exponential backoff on WinError 5/32, bounded) for all atomic finalization; lock files implemented with an OS lock (`msvcrt.locking`/portalocker) plus PID/start-time metadata, not bare existence checks; cooperative stop via flag file (like GTM's `PAUSE_DB`) and kill the **process tree** for ffmpeg children on timeout.
- Extraction rule: when copying a GTM module, strip machine assumptions, record the upstream file + commit hash in a header, and add a smoke test that runs it on Note5 (CPU-only parts) - don't assume it "just works" because it ran on DCS4.

**Warning signs:** `PermissionError` flaking one in N runs; mojibake in FTS hits; titles with `:` crash the connector at lesson 37; a path of length > 240 appearing in logs.

**Phase to address:** Phase 0 (conventions, utf-8/PYTHONUTF8, entry point), Phase 1 (path/atomic/lock helpers), Phase 2-3 (applied).

---

### Pitfall 12: HLS/MP4 download correctness - partial files that look complete, wrong rendition, lost audio offset

**What goes wrong:**
ffmpeg remuxing an HLS playlist can exit 0 on a truncated or discontinuous stream; the saved file is shorter than the lesson but passes a naive "file exists and > 0 bytes" check. ffmpeg may pick a low rendition; AAC-in-TS needs the ADTS->ASC bitstream filter for MP4; timestamp discontinuities between segments shift audio vs video (feeding Pitfall 1). Platform `download.url` MP4 and HLS differ in quality/duration slightly. Multi-hour immersions are single huge streams that fail late.

**How to avoid:**
- Prefer the platform-provided MP4 link when present (single file, supports HTTP Range resume, `Content-Length` known); HLS as fallback. Decide this in a Phase 3 spike on 3 lessons + one immersion and record the choice.
- Acceptance gate for every download: size within tolerance of metadata `size`, `ffprobe` duration within ~2 s of metadata `duration`, a full-decode integrity pass (`ffmpeg -v error -i f -f null -`) for at least a sampled set, then SHA-256, then `os.replace` from `.part`.
- Resume (Range) for MP4; for HLS use segment-level resume or per-chunk retries; do not restart a multi-GB immersion from zero.
- Select the highest-bandwidth variant explicitly; log chosen resolution/bitrate in the item record.
- Pace: 1-2 concurrent, jittered pauses `[project constraint]`; backoff on 429/5xx. Aggressive parallel segment fetchers (common in HLS downloaders) violate the platform pace rule - disable.

**Warning signs:** durations short by a few seconds to minutes; audio/video drift visible in longer files; 480p frames in a 1080p course.

**Phase to address:** Phase 3.

---

### Pitfall 13: Diarization problems - torchcodec/torchaudio decode failures, speaker identity assumptions, alignment

**What goes wrong:**
- pyannote 4.x (community-1) decodes audio via torchcodec, which needs a compatible FFmpeg (versions 4-7 reported) and a matching torch<->torchcodec pairing; on Windows it fails with "could not load libtorchcodec" or DLL errors, and PATH-based lookup isn't enough in venvs. `[WEB]` (HF/PyTorch forum posts; LOW-MEDIUM; some sources are unofficial)
- Gated HF model: needs an accepted license + token; unattended workers fail at `from_pretrained` or try the network at runtime; HF cache symlinks need Developer Mode/privilege on Windows (`WinError 1314` in older flows). `[WEB]`
- `SPEAKER_00` is per-file, not an identity: immersion 38 and 39 will not share labels; Q&A with many speakers inflates speaker count; overlapping speech splits words wrongly at turn boundaries; word timestamps (Pitfall 1) make speaker-per-word attribution wobble.
- Multi-hour diarization memory/time; chunking the file to cope renumbers speakers across chunks.

**How to avoid:**
- GTM already runs pyannote on DCS4 `[GTM]`: replicate that exact environment (Pitfall 4) rather than rediscovering the stack. If decoding is fragile, feed pyannote a preloaded `{waveform, sample_rate}` dict from ffmpeg-decoded 16 kHz mono instead of a file path (workaround reported in `[WEB]` sources; verify).
- Pre-download the model on DCS4 once, set `HF_HUB_OFFLINE=1` for the worker, keep the HF token in the DCS4 secrets dir (not Note5).
- Diarize the whole file in one pass; never chunk. Prefer pyannote's exclusive-speaker output when aligning to ASR words if available in the installed version (check release notes).
- Treat speakers as anonymous per item: expose `speaker` labels but never claim "instructor said" unless a per-item mapping exists (corpus yaml or manual), with heuristic default = most speaking time.
- Only diarize immersions (as planned), not 149 single-speaker lessons.

**Warning signs:** one speaker detected for a Q&A; 20+ speakers for a 3-person call; DLL errors only under Task Scheduler; first run of the day downloads models.

**Phase to address:** Phase 2 (env + decode path), Phase 6 (immersions).

---

### Pitfall 14: LLM extraction silently truncating, thinking, or emitting invalid JSON

**What goes wrong:**
Ollama's context window defaults are small relative to a lesson/immersion transcript; input is truncated silently and facts only come from the first third of the lesson; thinking-capable models (qwen3) spend the budget on `<think>` and return empty/invalid JSON; structured output cut at `num_predict` is invalid; the same prompt yields different facts per run.

**How to avoid:**
- Set `num_ctx` and `num_predict` explicitly per call; compare `prompt_eval_count` to your own token estimate and **fail the item if input was truncated**. `[WEB]` (multiple sources describe silent truncation; Ollama-specific numbers vary by version/VRAM - verify on DCS4's version)
- Disable thinking for extraction (or strip it) and use JSON-schema-constrained output; validate against the schema, retry once, then mark `label_failed` (never store partial JSON).
- Windowed extraction with overlap on segment boundaries for long transcripts (map-reduce for multi-hour immersions); dedupe within a run by `(seg range, normalized quote)`.
- Routing rule from GTM: short items vs long; paid Haiku batch only after preflight/estimate/cap/approval `[GTM]`.
- Record `label_run` metadata (model, digest, prompt hash, schema version, token counts).

**Warning signs:** all facts from the first N minutes; output JSON ends mid-string; `done_reason: length`; facts count scales with prompt trimmed rather than lesson length.

**Phase to address:** Phase 4.

---

### Pitfall 15: Search - chunks that lose their timestamps, FTS5 syntax crashes, no Portuguese stemming, silent embedding truncation

**What goes wrong:**
- Chunks (1500 chars / 200 overlap) are cut from flat text; a search hit can't be resolved to `@mm:ss` because chunk -> segment mapping wasn't stored (or chunks are cut from `lesson.md` including inline image links, polluting embeddings).
- LLM-authored queries contain `-`, `:`, quotes, `*`, `NEAR`; FTS5 raises syntax errors. `[EXP]` (FTS5 query grammar)
- `unicode61` folds diacritics by default so `desocupação`/`desocupacao` match, but the Porter stemmer is English-only: `desocupar`/`desocupação` don't match; recall for PT depends on embeddings/hybrid. `[WEB]` + `[EXP]`
- Embeddings: bge-m3 context is 8192 tokens; if `num_ctx` for the embedding call is lower, input is silently truncated; changing model/dimension without tagging vectors mixes incompatible vectors; GPU embed jobs contend with others (Pitfall 5). `[WEB]`
- External-content FTS5 tables drift from base tables when triggers are skipped (bulk loads, transcript re-registration); symptom: rowid lookups succeed but `MATCH` misses; fix by `rebuild`. `[WEB]` (unresolved forum report; treat as symptom to guard)

**How to avoid:**
- Chunk **from segments**: each chunk stores `(transcript_id, first_seg, last_seg, start_ms, end_ms)`; chunk text excludes markdown/images. `search` returns the time range; `cite` returns the quoted segments.
- Sanitize user/LLM queries: quote tokens (`"term"`), escape `"`, or provide `--raw` for advanced use; unit tests with hostile strings.
- Hybrid search: FTS5 (BM25) + bge-m3 cosine with reciprocal-rank fusion; test with PT queries on Module 01 ("desocupação procedure") including accent-less and inflected forms.
- Store `embedding_model`, `dim`, `model_digest`, `normalized` per vector row; check `num_ctx >= chunk tokens`; brute-force cosine over a few thousand chunks is enough (30 h of text ~ low thousands of chunks) - don't add a vector DB.
- `kas verify` includes `INSERT INTO fts(fts) VALUES('integrity-check')` and row-count parity between content and FTS; use one transactional path for content + FTS writes.

**Warning signs:** `search` returns text but no time; `fts5: syntax error` in MCP calls; PT recall gaps for inflected terms; mixed-dimension vectors.

**Phase to address:** Phase 1 (content/FTS schema, parity check), Phase 4 (chunking, hybrid, query sanitation).

---

### Pitfall 16: MCP server on Windows - stdout pollution, encoding, oversized results, privacy leakage across corpora

**What goes wrong:**
- A stray `print()` or library log on stdout corrupts the stdio JSON-RPC stream; Windows cp1252 default breaks PT characters in tool responses; Windows entry-point shims/`python` Store alias launch the wrong interpreter.
- `lesson` returns an entire transcript (tens of thousands of tokens) and clients truncate or reject it.
- The server opens the DB read-write while the pipeline writes (lock contention, `database is locked`), or serves a schema mid-migration.
- One MCP server exposes all corpora; the CIM session can query `infonova` (company) data, violating "personal and company data never mix."
- Corpus text is untrusted input to the consuming LLM (prompt injection via transcript/materials); tool results should be framed as data. `[EXP]`

**How to avoid:**
- All logging to stderr/file; `PYTHONUTF8=1` and explicit UTF-8 stdio in the server entry; point MCP config at the venv's `python.exe -m kas.mcp` by absolute path.
- Hard output caps and pagination on `search`/`lesson`/`facts` (default top-k, `max_chars`, `cursor`); `lesson` returns outline + requested range, not the whole file; every result includes `corpus`, `item_id`, `start_ms`, `quote`.
- Open SQLite read-only (`file:...?mode=ro`, `PRAGMA query_only=ON`, `busy_timeout`), WAL on the writer side, `PRAGMA user_version` check with a clear "migrate required" error.
- **One MCP server instance per corpus** (or an explicit allowlist in config) wired per consuming project; default `learning` only for CIM.
- Contract tests: MCP smoke test from a real client session on Windows (launch, list tools, call `search` with an accented query).

**Warning signs:** client reports "invalid JSON" on first call; garbled accents in responses; tools slow/timeouts on `lesson`; CIM sees company data.

**Phase to address:** Phase 4 (server), Phase 5/7 (privacy scoping before the infonova corpus exists).

---

### Pitfall 17: Fork drift when "extract and generalize" GTM code

**What goes wrong:**
KAS copies GTM modules, edits them, and the two diverge; Phase 7 (GTM migration) then needs a reconciliation nobody budgeted. Copied code carries GTM concepts (`source_system` per (system, company), `infonova` naming, `PAUSE_DB`, `D:\` paths) that don't fit `learning`. Generalizing before a second corpus needs it (violates the project's own rule) bloats Phase 1.

**How to avoid:**
- Per extracted file: header with upstream path + commit hash/date, and a short "changes from upstream" list; keep a `docs/extraction-log.md`.
- Characterization tests run against copied code first (golden inputs from GTM), then refactor; keep the changed seams (paths, corpus config, company key) narrow.
- Map `company` -> `corpus`/`tenant` explicitly in a decision note before Phase 1; don't carry a `company` column that is always `NULL`.
- Do not touch GTM live code/runs; read-only copy only `[project constraint]`. Phase 7 plan starts from the extraction log.

**Warning signs:** two implementations of `repo.verify`; bug fixed in GTM not in KAS; `infonova` strings in KAS code.

**Phase to address:** Phase 1-2; revisit at Phase 7 planning.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| LLM emits `t` timestamps directly | Simpler prompt | Citation drift; Core Value broken | Never |
| "Skip if output exists" idempotency | Fast reruns | Stale outputs after any param change | Never (use versioned keys) |
| Copy video into repo and keep raw copy | Simple code | 2-3x disk; overflows 85 GB | Never on Note5 |
| Run GPU jobs ad hoc via ssh before the queue exists | Phase 2 unblocked quickly | Collisions with GTM; lost jobs on session end | Only a single Module-01 smoke run, with foreign-process guard |
| `device="auto"` for faster-whisper | Works anywhere | Silent CPU fallback, 20-60x slower | Never in the worker |
| Single environment on DCS4 shared with GTM | No setup | One upgrade breaks live GTM runs | Never |
| Storing signed URLs / tokens in DB for retry | Easy resume | Expired URLs, leaked secrets | Never |
| Title-based paths | Human-readable tree | Illegal chars, collisions, MAX_PATH | Never as keys; only as optional aliases |
| Facts deduped by text similarity | Smaller fact table | Loses distinct citations; hides drift | Only within a single label run |
| Skipping the offset/beep fixture | Saves a day | Systematic 0.3-2 s citation error across 149 lessons | Never |
| Putting DB on SMB share for dispatch | One shared state | WAL/locking corruption-class bugs | Never |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Curseduca BFF (`clas.curseduca.pro/bff/aulas/<uuid>/watch`) | Treating undocumented BFF as stable; enumerating all platform courses | Pin response shape with schema validation; fail loudly on shape change; allowlist from user's courses page |
| `player.curseduca.pro/videos/<id>` | Caching `download.url`/`watch.hls` | Fetch fresh before each download; persist only IDs |
| Bunny Stream HLS / CDN tokens | Ignoring `expires`, IP binding, Referer rules; parallel segment storms | Refresh metadata on 403 once; send needed headers; 1-2 concurrent with pauses |
| faster-whisper (ctranslate2) | Upgrading packages without matching CUDA/cuDNN; `device="auto"`; defaults left on | Pinned worker venv, fail-closed GPU assert, params recorded per transcript |
| pyannote community-1 | Letting torchcodec decode on Windows; online model fetch at runtime | Preloaded waveform input; `HF_HUB_OFFLINE=1`; replicate GTM env |
| Ollama (bge-m3, qwen3:14b) | Default `num_ctx`; thinking mode; resident models blocking VRAM | Explicit `num_ctx`/`num_predict`, `think` off, `keep_alive: 0` after batch, truncation check |
| SQLite FTS5 | Raw user queries; external-content desync; English stemmer | Sanitized queries, parity/integrity check, hybrid with embeddings |
| MCP (stdio, Windows) | stdout logging; cp1252; unbounded results | stderr logging, UTF-8, pagination, read-only DB |
| Windows OpenSSH / Task Scheduler | Assuming interactive PATH/env; children tied to session | Resident pull worker started by Task Scheduler with explicit env |
| Windows Defender / OneDrive / indexer | Leaving corpus root in scanned/synced scope | Exclude corpus root; keep outside OneDrive |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Shipping video to DCS4 | Network saturation, disk on both ends | Extract audio+frames on Note5; send Opus only | At ~40-50 GB course scale |
| Hashing/scanning 40-50 GB with Defender real-time scan | Slow downloads/verify, CPU spikes | Exclusion for corpus root, stream-hash while downloading | First full-course run |
| Whisper VRAM + resident pyannote + Ollama models together | OOM, 0.8x throughput | Single heavy job; unload models; queue | Any concurrent GTM+KAS use |
| Frame extraction on screen-share immersions | Tens of thousands of JPEGs | Per-hour cap, min gap | First multi-hour immersion |
| Whole-immersion LLM prompt | Truncation, JSON errors, hours-long call | Windowed map-reduce | > ~20-30k tokens (check `num_ctx`) |
| Single-transaction ingestion of a huge course | Long write lock blocks MCP reads | Per-lesson transactions, `busy_timeout`, WAL | Phase 6 bulk ingest |
| Brute-force vectors without model tagging | Quiet quality loss after model change | Tag + re-embed workflow | Any embedding model change |
| Polling results over SMB with tiny intervals | Chatty network, partial reads | Manifest-last completion marker (GTM `index.json` pattern `[GTM]`), 5-10 s poll | Large result sets |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Token/signed URL in logs, tracebacks, ffmpeg stderr, HAR | Account takeover, ban | Central redactor, `-loglevel error`, log-grep test, scratch dir for captures |
| Secrets under repo or corpus folder, or checked-in by a not-yet-initialized git repo (project is not a git repo yet) | Leak on first `git add .` | `.gitignore` first (`*.env*`, `.kas/`, `raw/`, `media/`), secrets only in `<KAS_SECRETS_DIR>` |
| Notepad BOM/CRLF in `.env` files | Auth fails with misleading error | Read with `utf-8-sig`, strip whitespace, validate keys, print key names never values |
| HF token and DCS4 credentials stored on Note5 | Wider blast radius | Per-machine secrets dir; worker credentials only on DCS4 |
| Mixed corpora served by one MCP | Company/personal data crossing projects | Per-corpus server/allowlist; corpus in every response |
| Platform scraping beyond personal use/terms; high concurrency | Account suspension | Personal offline use, 1-2 concurrent + pauses, stop on 401, terms check recorded in Phase 3 notes |
| Browser-profile credential extraction | Brittle + security-sensitive tooling | User-driven token intake into secrets file only |
| Prompt injection through transcript content in MCP results | Misdirected consumer LLM | Return as quoted data with provenance; no instruction-following tools driven by corpus text |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Failing with a traceback on 401 | User doesn't know what to do | One-line message: "session expired; refresh token at <path>; resume with `kas run ...`" |
| Run progress not visible for multi-hour detached runs | User can't tell stuck from busy | Heartbeat + `kas status` showing stage, lesson, bytes, ETA, free space |
| `cite` returns a timestamp without a playable pointer | User can't verify | Return `quote`, `@mm:ss`, local media path, and frame path; optional `ffplay` hint |
| Facts with no confidence/provenance | Over-trust of instructor claims | Show `claim_by`, verifier status, review state |
| Silent skips (policy, no video) | "Missing" lessons discovered months later | Per-lesson terminal states in the report |
| English CLI but Portuguese content mangled in terminal | Unreadable output | UTF-8 console setup in entry point |

## "Looks Done But Isn't" Checklist

- [ ] **Download:** often missing duration/decode verification - verify `ffprobe` duration vs metadata, SHA-256, `.part` -> replace.
- [ ] **Transcript:** often missing language/probability and params - verify they are stored and the language matches siblings; last segment end ~ media duration.
- [ ] **Citations:** often missing quote-substring gate - verify rejected facts exist and a planted bad fact is caught.
- [ ] **Offset fixture:** often missing audio/video start-offset test - verify beep/flash fixture passes on Note5 and DCS4.
- [ ] **GPU run:** often silently CPU - verify `nvidia-smi` activity and recorded `device`.
- [ ] **Idempotency:** often missing re-run test - verify identical counts on second run; new version on param change.
- [ ] **Disk:** often missing single-copy check - verify repo size ~ raw size (not 2x) and reserve check on the target volume.
- [ ] **Dispatch:** often missing retry/duplicate test - verify killing worker mid-job then rerun yields one result.
- [ ] **Redaction:** often missing token grep - verify logs/DB contain no token or signed-URL query strings.
- [ ] **MCP:** often missing real-client test on Windows - verify accented query, output caps, read-only mode.
- [ ] **Phase 6 counts:** often tautological - verify against the rendered courses page, per-lesson terminal states, duration totals.
- [ ] **FTS5:** often desynced - verify integrity-check and row parity.
- [ ] **Immersions (38, 39):** often untested - verify one multi-hour synthetic file through download -> transcribe -> diarize -> label before Phase 6.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Citation drift found late | HIGH | Add verifier + offset fixture; mark all facts `stale`; re-resolve `t` from segment IDs (cheap if segment-addressable, else re-label everything) |
| Wrong language transcript | LOW | New transcript version with constrained language; relabel affected lesson |
| CUDA/cuDNN breakage | MEDIUM | Rebuild worker venv from lockfile; restore GTM venv from its own freeze; never debug in the live env |
| GPU collision with GTM | LOW-MEDIUM | Kill KAS job via worker stop flag; unload Ollama models; rerun idempotently |
| Disk full mid-course | MEDIUM | Remove `.part`; relocate video via per-corpus root override (hash-verified move); resume (idempotent) |
| Leaked token/signed URL | MEDIUM | Revoke/re-login on platform; purge logs; rotate; add redaction test |
| FTS5 desync | LOW | `INSERT INTO fts(fts) VALUES('rebuild')`; add parity check |
| Embedding model change | MEDIUM | Re-embed by model tag; keep old vectors until switchover |
| Mixed-version results from skewed worker | MEDIUM | Quarantine results by `schema_version`; rerun on aligned worker |
| Wrong lesson scope ingested | LOW | Mark `skipped_policy`, keep blobs, exclude from `search` via corpus allowlist |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1 Citation drift | 1 (schema), 2 (fixture), 4 (verifier) | Beep/flash fixture within tolerance; golden 25 facts played back |
| 2 Garbled legal/numeric facts | 4, 6 | Numeric-grounding check; review queue empty before sign-off |
| 3 Whisper failure modes | 2 | Synthetic long file + silence/music fixtures; language flags |
| 4 CUDA/cuDNN/DLL drift | 2 (env, doctor), 5 | `kas doctor --gpu`; fail-closed assertion; RTF ~ benchmark |
| 5 Collision with GTM on DCS4 | 2 (guard), 5 (queue) | Foreign-process refusal test; one-at-a-time test across two corpora |
| 6 Remote dispatch | 2 (contract), 5 | Kill-worker/rerun test; Note5 sleep test; single-writer assertion |
| 7 Session/token handling | 0-1 (redactor), 3 | Log-grep test; expired-token run ends `needs_auth` and resumes |
| 8 Disk exhaustion | 1, 3, 6 | Module 01 disk accounting; reserve stop test |
| 9 Idempotency vs versioning | 1, 4 | Two identical runs = same counts; param change = new version |
| 10 Tautological verify | 3, 6 | Independent count vs rendered UI; per-lesson terminal states |
| 11 Windows path/encoding/locks | 0, 1, then applied in 2-3 | Hostile-title and accent tests; replace-retry test; long-path test |
| 12 Download correctness | 3 | Duration/size/decode gates on spike lessons + one immersion |
| 13 Diarization | 2, 6 | Diarize an immersion-like file under Task Scheduler; speaker count sanity |
| 14 LLM truncation/JSON | 4 | `prompt_eval_count` check; long-transcript test |
| 15 Search/chunk/FTS5 | 1, 4 | Hostile-query tests; PT inflection recall; parity check |
| 16 MCP on Windows | 4, 5/7 (privacy) | Real-client smoke test; per-corpus scoping |
| 17 GTM fork drift | 1-2, 7 | Extraction log; characterization tests |

## Phase-Specific Warnings

| Phase | Likely Pitfall | Mitigation |
|-------|---------------|------------|
| 0 Scaffold | Encoding/entry-point defaults; no `.gitignore` before first commit | `PYTHONUTF8`, utf-8 lint, `.gitignore` first, redactor stub |
| 1 Core | Skip-if-exists idempotency; double video copy; chunks w/o segment map | Versioned stage keys; single-copy repo; segment-addressable schema |
| 2 Media | Can't test GPU from Note5; CPU fallback; audio/video offset; hallucination loops | Minimal dispatch + guard now; fail-closed device; offset fixture; checkpointing |
| 3 Curseduca | Token expiry, URL leakage, CDN 403, truncated downloads, title paths | Redactor, fresh metadata per download, acceptance gates, ID-based paths |
| 4 Label/search/access | LLM timestamps, truncation, FTS5 syntax, MCP stdout/size | Segment-ID contract, verifier gate, query sanitizer, UTF-8/read-only server |
| 5 GPU queue | Queue blind to GTM processes; model residency | Foreign-process check, explicit unload, cross-corpus test |
| 6 Full course | Disk, tautological counts, immersions first seen at scale, session lifetime | Reserve stops, independent verification, early immersion rehearsal |

## Sources

- faster-whisper PyPI/README, CUDA/cuDNN pairing statements (ctranslate2 4.5+ <-> cuDNN 9; 4.4 <-> cuDNN 8): https://pypi.org/project/faster-whisper ; related issues https://github.com/SYSTRAN/faster-whisper/issues/1086 , https://github.com/OpenNMT/CTranslate2/issues/1806 - `[WEB]` MEDIUM
- cuDNN 9 DLL error write-up (third-party): https://runaihome.com/blog/cudnn-ops64-9-dll-error-fix-2026/ - LOW-MEDIUM
- Whisper timestamp/long-form behavior (paper): https://arxiv.org/pdf/2212.04356 ; hallucination/VAD/condition_on_previous_text discussion: https://www.popularai.org/p/whisper-hallucinations-during-silence ; stable-ts notes https://pypi.org/project/stable-ts/ - `[WEB]` MEDIUM
- pyannote community-1 model card and README: https://huggingface.co/pyannote/speaker-diarization-community-1 ; torchcodec Windows reports: https://discuss.huggingface.co/t/cannot-load-torchcodec/169260 , https://discuss.pytorch.org/t/torchcodec-wheels/218578 , https://github.com/meta-pytorch/torchcodec/issues/1006 ; HF symlink WinError 1314: https://discuss.huggingface.co/t/pyannote-speaker-diarization-winerror-1314-a-required-privilege-is-not-held-by-the-client/32624 - `[WEB]` LOW-MEDIUM (forums; some unofficial)
- Bunny CDN/Stream token authentication (expires, IP binding, directory tokens): https://docs.bunny.net/cdn/security/token-authentication/advanced , https://bunny.net/docs/stream/security - `[WEB]` MEDIUM-HIGH for the parameters; tenant configuration unknown
- Ollama context/keep_alive behavior (secondary sources): https://docs.ollama.com/faq , https://docs.spring.io/spring-ai/reference/api/embeddings/ollama-embeddings.html - `[WEB]` LOW-MEDIUM; verify on DCS4's Ollama version
- SQLite FTS5 (unicode61 diacritics, external content, rebuild): https://sqlite.org/fts5.html ; forum reports https://sqlite.org/forum/forumpost/676b5ba481 - MEDIUM
- Project history: `C:/Projects/KAS-Knowledge-Assimilation/PLAN.md` section 2 (GTM findings: large-v3, always detect language, one heavy GPU job, SHA-256 dedup, index.json completion marker, resident `--watch` worker) - `[GTM]` HIGH for the project's own measurements
- Domain experience on Windows file locking, encoding defaults, SQLite-over-SMB, Chromium profile locking, ffmpeg URL logging - `[EXP]`; items marked "verify in phase" should be turned into spikes/fixtures rather than trusted

---
*Pitfalls research for: local-first knowledge assimilation engine (course video -> citable corpus), Windows, remote GPU*
*Researched: 2026-11-28*
