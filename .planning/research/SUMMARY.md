# Project Research Summary

**Project:** KAS (Knowledge Assimilation)
**Domain:** Local-first knowledge assimilation engine: course-video connector -> media pipeline -> labeled, citable SQLite/FTS5 corpus, exposed via CLI + read-only MCP; GPU work offloaded from Note5 (Windows laptop, no GPU) to DCS4 (Windows, RTX 4090)
**Researched:** 2026-11-28
**Confidence:** MEDIUM overall

## Executive Summary

KAS is a single-owner, local-first ingestion engine. Its value is that every extracted fact is citable to an exact source span (`@mm:ss` plus frame) and that reruns never duplicate or lose work. Experts building this shape use read-only connectors that stage raw data first, an idempotent ledger-driven stage pipeline, a content-addressed blob store plus one relational index per corpus, compute isolated behind a job boundary, and a thin read-only access layer. The GTM-proven rules (large-v3 with language auto-detect, SHA-256 dedup, `.tmp` -> replace writes, marker-last completion, one heavy GPU job at a time) are well supported.

Recommended stack: Python 3.13 on Note5 with `uv`, Typer, pydantic/pydantic-settings, the official `mcp` 2.x SDK (`MCPServer`, stdio, read-only), SQLite (WAL, FTS5 `unicode61` with diacritics removed) plus float32 embedding BLOBs searched with numpy and fused by RRF. DCS4 gets a GPU extra (faster-whisper 1.2.1 large-v3, pyannote.audio 4.1.x community-1, Ollama qwen3:14b and bge-m3). Note5 never installs torch. Remote GPU dispatch is a small, idempotent, single-worker job service on DCS4 that Note5 always initiates. Only Opus audio (about 14 MB/h) and text cross the LAN. Kernels (transcribe, diarize, label, embed) are pure, DB-free functions behind an `Executor` interface, and only Note5 writes `kas.db`.

Main risks are citation integrity, not GPU speed. The LLM must never emit times; it cites stable segment IDs and the system resolves integer-millisecond times and verifies quotes mechanically. The GPU path must be dispatched remotely from Phase 2 and coexist with GTM's live jobs on DCS4 (foreign-process guard, fail-closed CUDA). The critical path of the full course is download pacing, token lifetime and disk (40-50 GB video on 85 GB free), not GPU time (about 30 GPU-minutes for the main course).

## Key Findings

### Recommended Stack
- Packaging: `uv` + `pyproject.toml` (hatchling, src layout, one distribution `kas` with `gpu` and `dev` extras). Note5 installs the light base; DCS4 installs `kas[gpu]`. Python 3.12/3.13 (numpy 2.5 needs 3.12+).
- Config: flag > env > `~/.kas/config.yaml` > default, resolved once by pydantic-settings into an immutable `CorpusContext`.
- Typer 0.29.x (CLI); pydantic 2.14 / pydantic-settings 2.16 (models, layering); `mcp` 2.3.x (`from mcp.server import MCPServer`, stdio, read-only; pin `mcp>=2.3,<3`); SQLite stdlib with WAL, `busy_timeout`, `foreign_keys=ON`, never on a network share; httpx2 2.16 (connector and GPU client); ffmpeg 9.x (Opus, keyframes, durations; CPU, Note5).
- GPU (DCS4 only): faster-whisper 1.2.1 + ctranslate2 4.9.x (large-v3, `int8_float16`, VAD, word timestamps, `language=None`, not turbo); pyannote.audio 4.1.x community-1 (immersions only, `token=`, in-memory waveform); Ollama (localhost only) with qwen3:14b and bge-m3.
- Search: FTS5 + float32 BLOBs + numpy brute-force cosine + RRF; sqlite-vec deferred until about 1e6 chunks.
- Version constraints: faster-whisper needs ctranslate2 >=4,<5 and CUDA 12 + cuDNN 9; pyannote 4.x needs torch >=2.8, torchaudio >=2.8, torchcodec >=0.7. Freeze GTM's working DCS4 set first and use it as the baseline. Never `pip install -U` in the live GTM env. Never `device="auto"` in the worker. Never `language="pt"` (translates English audio).

### Expected Features

**Table stakes (v1):** idempotent resumable ingestion (cursor committed with records, per-(unit, stage) ledger, `.tmp` -> replace, OS file locks, heartbeat runs); registry; SHA-256 blob repo with dedup and verify (single physical copy of video); disk preflight against the target volume; polite read-only connector (1-2 concurrent, pauses, clean stop on 401, allowlist from the user's courses page); reconciliation with explicit per-lesson terminal states; audio, ASR with word timestamps and VAD; timestamped segments in the DB (`lesson.md` is a derived view); keyframes with `index.json` (`pts_time`); `lesson.md` with frames inline; FTS5 (diacritics-insensitive) + bge-m3 via RRF; a shared citation payload on every hit (`corpus`, `item_id`, `start_ms`, `end_ms`, `quote`, `frame_ref`, source URL, `blob_sha`); `course-auction` label schema with validation and retry; bounded MCP responses; read-only DB; failure quarantine and run report; remote GPU submit with one heavy job at a time.

**Differentiators:** fact-level citations with grounding verification (`quote` + deterministic checks; failures hidden by default); `cite` evidence bundle (transcript window, frame path, deep link at `t`); domain schemas as data (`legal_refs`, `procedures`, `figures_formulas`, CIM links); relabel/re-embed idempotent by (content hash, schema version, model, prompt hash); retrieval golden set via `kas eval`; diarization for immersions only; glossary biasing after measurement; `kas reindex`.

**Defer:** frame OCR/VLM (v1.x, only if golden set shows on-screen-only misses); reranker; knowledge graph; web UI; built-in chat; audio overviews; writable MCP tools (out of scope); infonova migration, APEX, other connectors (next milestones); paid labeling (only behind preflight, estimate, cap, approval).

### Architecture Approach

Hard rule: single writer. `kas.db` and the blob repo are only opened on the owner machine (Note5). DCS4 never touches the DB. GPU work crosses the boundary as content-addressed job bundles; Note5 ingests results in its own transaction. SQLite documents network filesystems as unsafe, and WAL needs same-host shared memory.

**Major components:**
1. config / `CorpusContext` (what/where/secret with provenance; `kas doctor`).
2. core: db (migrations via `user_version`), repo (`repo/ab/cd/<sha256>`), registry, runs/cursors, stage ledger keyed by `(unit, stage)` with `stage_version` and `input_fingerprint`, locks.
3. pipeline: `Stage` protocol (`select`, `plan`, `ingest`); runner loops collect -> ingest -> submit; `LocalExecutor` and `RemoteExecutor` are interchangeable and keyed by `job_key`.
4. connectors (curseduca): stage raw, parse pure, fetch to `.part` with size check; GET/HEAD-only HTTP; 401 = `SessionExpired` clean stop.
5. media CPU: ffprobe, Opus, keyframes + `index.json` (marker last), `lesson.md` renderer.
6. kernels (DB-free, GPU side): transcribe, diarize, label, embed; `(input files, params) -> output files`.
7. gpu.client (Note5) / gpu.worker (DCS4): shared `gpu/protocol.py`; resident single-job worker under Scheduled Task (At log on, interactive); GPU guard.
8. label engine: prompt assembly, sectioning, validation, deterministic verifier; schemas in `label/schemas/*.yaml`.
9. search: chunker (1500/200 with time map), embed store, hybrid RRF.
10. access: CLI and MCP over one `services` layer; read-only connection.

**Patterns:** kernel/Executor split (`plan` on Note5 -> `kernel` anywhere -> `ingest` on Note5 in one transaction); ledger-driven idempotency (done iff ledger done AND version matches AND fingerprint matches); marker-last outputs; provenance as a join (`segments` -> `chunks` -> `facts` carry `item_id`, `transcript_id`, `seg_id`, `start_ms`, `end_ms`); deterministic fact verification at ingest; paths stored only as SHA-256 or corpus-relative.

### Critical Pitfalls
1. **Citation drift** (LLM-emitted or chunk-start timestamps, stale transcripts, audio/video offset). Avoid: LLM outputs `seg_ids` only; system resolves `start_ms`/`end_ms`; outputs versioned by `(input sha, stage, params hash)`; re-transcription marks facts `stale`; frame = latest `pts_time` at or before `start_ms` within tolerance, else null; beep/flash offset fixture in Phase 2; ~25-fact golden set before Phase 6.
2. **Garbled legal/numeric facts.** Avoid: verbatim quote substring gate (normalized); numeric grounding (numbers in `text` must appear in `quote` after PT normalization); `as_spoken` vs `normalized`; `claim_by: instructor`; review queue before Phase 6 sign-off.
3. **Whisper failure modes** (wrong language, silence hallucinations, repetition loops, long-file drift). Avoid: store `language` and `language_probability`; flag low confidence; store `compression_ratio`/`no_speech_prob`; flag, never delete, known hallucination phrases; JSONL checkpointing; synthetic multi-hour test in Phase 2.
4. **CUDA/cuDNN drift and silent CPU fallback** (and breaking GTM). Avoid: new KAS venv from GTM's freeze; `uv.lock`; fail closed on `device == "cuda"`; record versions and `nvidia-smi` in every transcript; no `pip install -U` in live env.
5. **Collision with GTM's live GPU work on DCS4.** Avoid: `nvidia-smi --query-compute-apps` guard (refuse on foreign VRAM/utilization unless overridden); PAUSE flag; Ollama `keep_alive: 0` after batches; KAS writes nothing under GTM paths.
6. **Remote dispatch on Windows** (sessions die, path skew, half-written results, two writers, clock skew, code skew). Avoid: pull-based resident worker under Scheduled Task; only Note5 writes `kas.db`; path-free job specs with SHA inputs; `.tmp` -> verify -> `os.replace`; worker-side counters for staleness; protocol version check both sides.
7. **Session tokens** (expiry, leakage in logs/ffmpeg stderr/URLs, persisted signed URLs, browser-store extraction). Avoid: user-provided token file in secrets dir (missing = clear error); central redactor; `ffmpeg -loglevel error`; never persist signed URLs (fetch metadata fresh); 401 -> `needs_auth` clean stop; no browser-profile decryption.
8. **Disk exhaustion** (double/triple video copies on 85 GB). Avoid: single physical copy by SHA; reserve-aware preflight re-checked per lesson; KAS-owned `.part` janitor; per-corpus root override; frame cap per hour; corpus root outside OneDrive.
9. **Idempotency that skips instead of versions.** Avoid: versioned keys; immutable rows with `active` pointer; labels as runs; test identical counts on rerun.
10. **Tautological verification.** Avoid: allowlist from rendered courses page; independent UI counts (~149 lessons); terminal lesson states; duration and transcript-coverage checks.
11. **Windows path/encoding/locks.** Avoid: IDs in paths; `encoding="utf-8"` everywhere; `PYTHONUTF8=1`; `replace_with_retry` on WinError 5/32; OS locks with PID metadata; kill ffmpeg process trees.
12. **Download correctness** (truncated files exiting 0, wrong rendition, audio offset). Avoid: MP4 with Range preferred; HLS fallback; gates on size, duration (~2 s), decode check, SHA-256, then replace; no parallel segment fetchers.
13. **Diarization** (torchcodec on Windows, runtime model fetch, SPEAKER_xx not identity). Avoid: DCS4 only, immersions only; `HF_HUB_OFFLINE=1`; in-memory waveform; anonymous speakers per item.
14. **LLM truncation and invalid JSON.** Avoid: explicit `num_ctx`/`num_predict`; thinking off; schema-constrained output; fail item on truncation; windowed map-reduce for immersions.
15. **Search pitfalls** (chunks lose time, FTS5 syntax errors, English-only stemmer, silent embedding truncation, FTS desync). Avoid: chunk from segments with time range; sanitize queries; hybrid for PT inflection; tag vectors with model and dim; FTS integrity-check and parity in `kas verify`.
16. **MCP on Windows** (stdout pollution, cp1252, unbounded results, cross-corpus leakage, prompt injection). Avoid: stderr logging; UTF-8 stdio; caps and pagination; read-only SQLite; one MCP server per corpus; corpus text framed as quoted data.
17. **Fork drift from GTM.** Avoid: `docs/extraction-log.md`; characterization tests before refactor; `company` mapped to `corpus`; never touch GTM live code.

## Resolved Conflicts

1. **Remote GPU transport: SMB spool (ARCHITECTURE) vs gpud HTTP service (STACK).** Both agree on single writer, idempotent jobs, only audio and text crossing the LAN, one resident worker, and the Executor seam. **Decision for v1: gpud HTTP service on DCS4 behind `RemoteExecutor`**, LAN-bound, bearer token, one Private-profile firewall rule. Reasons: (a) query-time embedding needs a synchronous endpoint anyway, and Ollama must stay on localhost, so a small LAN service is needed regardless; (b) it gives status, cancel and idempotency without directory polling; (c) the SMB spool has known cache-delay, credential and locking weaknesses. **Fallback:** the SMB spool with the same `job_key` and files, behind the same interface, if the Phase 2 spike shows the port is blocked by policy. Do not build both in Phase 2. **Spike that decides it (first days of Phase 2):** (1) Scheduled Task interactive worker runs CUDA transcription with real process memory in `nvidia-smi`; (2) Note5 -> DCS4 request succeeds through the Private firewall profile; (3) killed worker mid-job resumes to one result.
2. **Query-time embedding.** ARCHITECTURE proposed direct HTTP to DCS4 Ollama, which conflicts with STACK and PITFALLS (Ollama on localhost only). **Resolved:** query embedding goes through gpud `/embed`; Ollama stays on `127.0.0.1`. If unreachable: FTS-only results with an explicit degraded flag.
3. **MCP SDK version.** ARCHITECTURE warned plain `pip install mcp` may give 1.x. STACK verified 2.3.0 on PyPI on 2026-11-28. **Resolved:** pin `mcp>=2.3,<3`; confirm stdio `run()` and annotations in Phase 4.
4. **DCS4 Python version.** STACK says 3.12 or 3.13; ARCHITECTURE notes 3.13 wheels for ctranslate2/torch/pyannote are unverified. **Resolved:** decide in the Phase 2 environment freeze.
5. **GPU queue timing.** PLAN/PROJECT put it in Phase 5; STACK, ARCHITECTURE and PITFALLS all say Phases 2-3 cannot be verified without remote dispatch. **Resolved:** minimal single-job dispatch moves into Phase 2; Phase 5 becomes hardening.

## Implications for Roadmap

Keep PLAN numbering 0-6. Phase 2 is restructured (GPU dispatch pulled in); Phase 5 is narrowed.

### Citation contract (must land in Phase 1, before the label schema)
1. **Segment IDs:** transcripts persisted as segments with stable `seg_id` per `transcript_id`; LLM sees `[S0123] text`, returns `seg_ids`, never times.
2. **Time units:** integer `start_ms`/`end_ms` in DB and JSON; `mm:ss` rendered only at the edge.
3. **Fact span:** both `start_ms` and `end_ms`. PROJECT.md's `{text, src, t, frame?}` should become `{id, text, quote, seg_ids, item_id, transcript_id, start_ms, end_ms, frame_ref?, claim_by, status}`.
4. **Quote:** verbatim; mechanical normalized substring check against the cited range; failures stored `rejected`.
5. **Versioned outputs:** `transcript_id` keyed by `(input sha, stage, params hash)`; facts reference `transcript_id`; re-transcription marks dependents `stale`.
6. **Frame rule:** `pts_time` from ffmpeg `showinfo`; latest frame at or before `start_ms` within a stated tolerance, else null.
7. **Numeric grounding:** numbers in `text` must appear in `quote` after PT normalization.

### Phase 0: Scaffold, config, conventions
- Rationale: everything takes a `CorpusContext`; cheap conventions now.
- Delivers: repo, `pyproject.toml` (uv, hatchling), `kas --help` on Note5, `.gitignore` first (`*.env*`, `.kas/`, `raw/`, `media/`), `CorpusContext` resolver, `corpora/learning.yaml` loader, `kas doctor` (remote-drive refusal, free space, secrets presence, ffmpeg), redactor stub, `PYTHONUTF8=1`, `docs/extraction-log.md`.
- Avoids: Pitfalls 7, 11, 17.

### Phase 1: Core data model and idempotency
- Rationale: citation and idempotency rules are foundations; retrofitting is HIGH recovery cost.
- Delivers: migrations; `kas.db` (WAL); blob repo (`put`/`get`/`verify`, single copy); registry with `UNIQUE(source_system_id, external_id)`; runs with heartbeat; cursors; stage ledger; OS locks; `replace_with_retry`; path helpers; `segments`; versioned `transcripts`; facts/labels schema with the citation contract; FTS5 external-content with parity check; `kas verify` skeleton.
- Avoids: Pitfalls 1 (schema), 8, 9, 15 (chunk-to-segment map, FTS parity), 17.

### Phase 2: Media and minimal remote GPU dispatch
- Rationale: Note5 cannot verify transcription without DCS4; this proves local MP4 -> transcript -> FTS hit end to end and must coexist with GTM.
- Delivers: DB-free transcribe kernel extracted from GTM; `gpu/protocol.py`; gpud worker (single job, resident, Scheduled Task interactive, fail-closed CUDA, heartbeat, marker-last results, GPU guard with `nvidia-smi` and PAUSE); `RemoteExecutor` and `LocalExecutor`; DCS4 env frozen from GTM; ffprobe, Opus 16 kHz mono, keyframes + `index.json`, transcript registration into segments and FTS, `lesson.md`; offset fixture (beep/flash, 0.5 s offset) on Note5 and DCS4; synthetic multi-hour file with silence and music; JSONL checkpointing; language flags stored; large-v3, `language=None`.
- Avoids: Pitfalls 1 (fixture), 3, 4, 5, 6.

### Phase 3: Curseduca connector (parallel with late Phase 2)
- Rationale: depends only on Phases 0-1; the platform and session risk should be proven early.
- Delivers: token file in `<secrets>\.env.curseduca`; read-only HTTP with 1-2 concurrency and jitter; raw staging before parse; BFF schema validation; allowlist from the courses page; lesson state machine with terminal states; fresh metadata per download; MP4 with Range resume, HLS fallback; acceptance gates (size, duration, decode, SHA-256, replace); reserve-aware preflight; 401 -> `needs_auth` with resume command; redaction tests.
- Avoids: Pitfalls 7, 8, 10, 12.

### Phase 4: Label engine, search, access
- Rationale: depends on the segment store and verified GPU path; verifier must be a gate.
- Delivers: `course-auction` schema as YAML; segment-ID prompt contract; sectioned long-transcript handling; schema validation with one retry then `label_failed`; deterministic verifier (quote substring, numeric grounding, `end_ms` within duration, frame resolves, `claim_by`); label runs; chunker (1500/200 from segments with time map; decide characters vs tokens in Phase 1); bge-m3 via gpud; hybrid RRF; query sanitizer; CLI and read-only MCP (`search`, `cite`, `facts`, `lesson`, `outline`, `status`) with caps and pagination; golden query set ("desocupação procedure"); Windows MCP smoke test with accented query.
- Avoids: Pitfalls 1, 2, 14, 15, 16.

### Phase 5: GPU queue hardening
- Delivers: priorities and FIFO across stages and corpora; `kas gpu status`; DCS4 cache purge and ack; Ollama `keep_alive: 0` lifecycle; GTM-coexistence policy; cross-corpus one-at-a-time test; stale-job takeover after reboot; Note5 sleep handling.
- Avoids: Pitfalls 4, 5, 6 (full).

### Phase 6: Full course and verification
- Delivers: diarization for immersions 38 and 39 (in-memory waveform); multi-hour immersion rehearsal through the full chain; full course with per-lesson disk re-checks; independent verification against the rendered courses page (~149 lessons, 12 main modules, ~20 bonus modules; class 43 excluded); hand-verified golden citation set (~25 facts played at `@mm:ss`); review queue for low-confidence legal/figure facts; `kas verify` (hashes, durations, transcript coverage, FTS parity, ledger vs outputs).
- Avoids: Pitfalls 2, 8, 10, 13.

### Phase ordering rationale
- Config and core first: every module needs the context, and the citation contract must precede any labeling.
- GPU dispatch in Phase 2: three independent sources agree Phases 2-3 cannot be verified without it.
- Connector in parallel with late Phase 2: depends only on Phases 0-1; reduces platform risk early.
- Labeling and search after transcripts and the verified GPU path; verifier lands with the label engine.
- Diarization and full-scale verification last: immersion, disk and count risks surface only at scale.

### Research flags
- **Phase 2 (needs research):** environment freeze (GTM `pip freeze`, driver, Python minor, CUDA tag); interactive-session worker confirmation; firewall and port test; pyannote in-memory decode; faster-whisper multi-window language detection signature.
- **Phase 3 (needs research):** token capture method and lifetime; BFF response shape; Bunny token and IP-binding behaviour; HLS vs MP4 spike on 3 lessons plus one immersion.
- **Phase 4 (needs research):** qwen3:14b vs successor on Portuguese legal text; long-transcript sectioning and context window; MCP 2.x API details; bge-m3 `num_ctx`.
- **Phase 6 (needs research):** immersion speaker counts, multi-hour memory and time, map-reduce labeling.
- **Phase 0, Phase 1, Phase 5 (standard patterns):** scaffolding, SQLite WAL and FTS5, ledger and cursor patterns, and queue hardening are established; Phase 1 only needs decisions, not research.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | MEDIUM-HIGH | Versions verified on PyPI 2026-11-28; medium on httpx2 parity, MCPServer stdio, Windows CUDA DLLs, pyannote Windows decode. |
| Features | MEDIUM | Project docs and GTM pipeline HIGH; market claims secondary, used only for scope. |
| Architecture | MEDIUM-HIGH | Single-writer rule from SQLite docs; medium on transport and LAN behaviour (spike). |
| Pitfalls | MEDIUM | GTM-tagged items HIGH; web-sourced CUDA, torchcodec and Bunny items MEDIUM-LOW; nothing verified against live Curseduca. |

**Overall: MEDIUM.** Phases 0-1 can start now; Phases 2 and 3 each depend on spikes.

### Gaps to address
- DCS4 baseline environment (blocks Phase 2): obtain GTM freeze, driver, Python minor; new venv only.
- Interactive-session GPU worker (blocks Phase 2): confirm GTM's supervisor model.
- Transport (HTTP vs SMB): HTTP for v1, reversible; switch if policy blocks.
- Ollama exposure vs query embedding: resolved via gpud `/embed`; confirm LAN latency.
- httpx2 parity (streaming, Range, MockTransport): spike in Phase 1/3; fallback httpx 0.29.
- pyannote 4.1 Windows decode: verify in-memory path vs torchcodec in Phase 2.
- Whisper multi-window language detection: check installed signature; flag low-probability items.
- Curseduca token capture and lifetime: user-provided token file; measure during first lessons.
- Bunny token/IP-binding: handle 403 with one refresh then stop; test from Note5 only.
- MCP 2.x API details: read official docs before Phase 4 server work.
- Label model quality on Portuguese legal text: config-only swap; benchmark once schemas exist.
- Chunk size units (characters vs tokens): decide in Phase 1.
- Video in repo vs separate `media/`: recommended in repo with overridable root; confirm disk accounting in Phase 3.
- Laptop sleep during long runs: power settings or defer full course to DCS4.
- Fact shape change vs PROJECT.md: update PROJECT.md Key Decisions in Phase 1 before freezing the label schema.

## Sources

**Primary (HIGH):** PyPI JSON API (2026-11-28) for typer, pydantic, pydantic-settings, mcp, httpx2, faster-whisper, ctranslate2, pyannote.audio, torch, torchcodec, fastapi, uvicorn, numpy and others; SQLite network-filesystem and WAL docs (sqlite.org/useovernet.html, sqlite.org/wal.html); faster-whisper README; pyannote-audio and CTranslate2 changelogs; MCP Python SDK repo; uv PyTorch integration guide; Ollama structured outputs and model pages; project files `PLAN.md` section 2 and `.planning/PROJECT.md`.

**Secondary (MEDIUM):** FastMCP 4 upgrade guide; httpx2 repo; Cyclopts config docs (rejected); sqlite-vec and vec1 docs (deferred); SQLite FTS5 docs; Bunny Stream token docs (tenant config unknown); Whisper paper and hallucination discussions; hybrid RRF practice write-ups.

**Tertiary (LOW, validate):** Windows Session 0 and GPU driver behaviour write-ups; cuDNN 9 DLL error write-ups; torchcodec Windows issue threads; HF symlink WinError 1314 thread; competitor and video-RAG pages (scope calibration only).

---
*Research completed: 2026-11-28*
*Ready for roadmap: yes (after the Phase 2 environment and transport spikes are scheduled)*
