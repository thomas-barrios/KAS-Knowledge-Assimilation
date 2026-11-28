# Requirements: KAS — Knowledge Assimilation

**Defined:** 2026-11-28
**Core Value:** Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.

## v1 Requirements

### Setup & Configuration (SETUP)

- [ ] **SETUP-01**: User can install KAS on Note5 with `uv` (light base, no torch) and run `kas --help`
- [ ] **SETUP-02**: User can install the GPU extra (`kas[gpu]`) on DCS4 in a new venv derived from GTM's frozen working environment, without touching GTM's live env
- [ ] **SETUP-03**: User can set the corpus root per machine (`--corpus-root` > `KAS_CORPUS_ROOT` > `~/.kas/config.yaml` > default `C:\KAS`) and override it per corpus
- [ ] **SETUP-04**: User can set the secrets dir per machine (`--secrets-dir` > `KAS_SECRETS_DIR` > `~/.kas/config.yaml` > default `~/.kas/secrets`); a missing secrets file is a clear error naming the expected path
- [ ] **SETUP-05**: User can declare a corpus in `corpora/<corpus>.yaml` (sources, schema, noise rules, relative paths) and KAS resolves it into one context with provenance of each setting
- [ ] **SETUP-06**: User can run `kas doctor` to check config, free space, secrets presence, ffmpeg, GPU service reachability, and refusal of network-drive corpus roots
- [ ] **SETUP-07**: Secrets and session tokens never appear in logs, console output, ffmpeg output, or committed files (central redactor with tests)

### Core Store & Idempotency (CORE)

- [ ] **CORE-01**: User can create an empty corpus (`kas corpus init learning`) with its own SQLite DB (WAL) and blob repo
- [ ] **CORE-02**: Every source system is registered (`source_system`), and every run is recorded with heartbeat and an incremental cursor committed in the same transaction as its records
- [ ] **CORE-03**: Files are stored once in a SHA-256 content-addressed repo with dedup against everything held (one physical copy of each video)
- [ ] **CORE-04**: Each (unit, stage) is tracked in a stage ledger with stage version and input fingerprint, so reruns skip completed work and redo only stages whose inputs, params or version changed
- [ ] **CORE-05**: Writes are atomic (`.tmp` → replace with Windows retry), completion markers are written last, and concurrent runs are blocked by OS-level locks
- [ ] **CORE-06**: Rerunning any stage on unchanged input produces identical row counts (no duplicates, no losses)
- [ ] **CORE-07**: User can run `kas verify` to check blob hashes, ledger vs outputs, durations, transcript coverage and FTS parity

### Citation Contract (CITE)

- [ ] **CITE-01**: Transcripts are stored as versioned segments with stable segment IDs and integer `start_ms`/`end_ms`; `mm:ss` is only rendered at the edge
- [ ] **CITE-02**: Every fact has `{id, text, quote, seg_ids, item_id, transcript_id, start_ms, end_ms, frame_ref?, claim_by, status}`; the label model cites segment IDs and never emits times
- [ ] **CITE-03**: Facts are verified deterministically at ingest (verbatim quote within the cited segments, numbers in text present in quote, span within duration, frame resolves); failures are stored as `rejected` and hidden by default
- [ ] **CITE-04**: A frame reference resolves to the latest keyframe at or before `start_ms` within a stated tolerance, else none
- [ ] **CITE-05**: Re-transcribing an item marks its dependent facts `stale` instead of silently mismatching

### Media Pipeline (MEDIA)

- [ ] **MEDIA-01**: A local video becomes mono 16 kHz Opus audio with SHA-256 and duration (ffprobe), on Note5
- [ ] **MEDIA-02**: Keyframes are extracted (scene > 0.12 + 1 frame / 5 min, max width 1280, frame cap per hour) with `index.json` carrying `pts_time`, written last
- [ ] **MEDIA-03**: Audio is transcribed with faster-whisper large-v3 (language auto-detect, VAD, word timestamps), storing language, language probability and quality flags (repeat, hallucination, low confidence)
- [ ] **MEDIA-04**: Immersion recordings are diarized (pyannote community-1) with a speaker per segment
- [ ] **MEDIA-05**: Transcripts and companions (audio, frames, diarization) are registered as items with FTS5 content
- [ ] **MEDIA-06**: User gets a `lesson.md` per lesson: transcript with frames inline at their timestamps (derived view, not double-indexed)
- [ ] **MEDIA-07**: An audio/video offset fixture and a synthetic multi-hour file pass through the pipeline with timestamps within tolerance

### Remote GPU (GPU)

- [ ] **GPU-01**: Note5 submits GPU jobs (transcribe, diarize, label, embed) to a single-worker service on DCS4 and receives results; only audio and text cross the LAN
- [ ] **GPU-02**: Jobs are content-addressed (`job_key` = hash of kind, inputs, params, model version); resubmitting returns the same result without recomputing
- [ ] **GPU-03**: Only Note5 writes `kas.db`; DCS4 never opens corpus DBs or repos
- [ ] **GPU-04**: The worker runs one heavy job at a time, fails closed if CUDA is unavailable, refuses work while a PAUSE flag or foreign GPU process (GTM) is active, and records library/driver versions per job
- [ ] **GPU-05**: A worker killed mid-job resumes or reruns to exactly one result; Note5 sleeping or disconnecting does not lose jobs
- [ ] **GPU-06**: User can see the queue and job states with `kas gpu status`, and jobs from multiple corpora run one at a time in FIFO/priority order
- [ ] **GPU-07**: Query-time embedding is served synchronously by the GPU service; if unreachable, search degrades to FTS-only with an explicit flag

### Curseduca Connector (CONN)

- [ ] **CONN-01**: User provides a session token file in the secrets dir; the connector uses it read-only (GET/HEAD) and never asks for a password
- [ ] **CONN-02**: Connector fetches the lesson tree and only takes courses shown on the user's courses page (allowlist; class 43 excluded)
- [ ] **CONN-03**: Connector stages raw API responses before parsing, and fetches watch + video metadata fresh per download (signed URLs never persisted)
- [ ] **CONN-04**: Videos download via the platform MP4 link with Range resume (HLS fallback), passing size, duration, decode and SHA-256 gates before replacing
- [ ] **CONN-05**: Free space is checked against a reserve before each lesson; download stops cleanly if short
- [ ] **CONN-06**: Requests are paced (1–2 concurrent, jittered pauses); 401 stops cleanly as `needs_auth` with a resume command; CDN 403 refreshes metadata once then stops
- [ ] **CONN-07**: Each lesson ends in an explicit terminal state (`processed`, `no_video`, `external_video`, `skipped_policy`, `failed`)

### Labeling (LABEL)

- [ ] **LABEL-01**: User can declare label schemas as data (`label/schemas/<name>.yaml`: prompt, JSON schema, routing, model)
- [ ] **LABEL-02**: The `course-auction` schema extracts descr, summary, module/lesson, topics, concepts, legal_refs, procedures, checklists, figures_formulas, risks_warnings, tools_sites, examples_cases and CIM links, each as cited facts
- [ ] **LABEL-03**: Labeling uses local qwen3:14b with schema-constrained output, explicit context limits, one retry on invalid output, then `label_failed`
- [ ] **LABEL-04**: Multi-hour transcripts are labeled in sections (map-reduce) without truncation
- [ ] **LABEL-05**: Relabeling is idempotent by (content hash, schema version, model, prompt hash)

### Search & Access (ACCESS)

- [ ] **ACCESS-01**: Transcripts are chunked from segments (1500 / overlap 200, with time map) and embedded with bge-m3 with module/lesson context
- [ ] **ACCESS-02**: User can search a corpus with hybrid FTS5 (diacritics-insensitive, sanitized queries) + vector search fused by RRF; every hit carries the shared citation payload
- [ ] **ACCESS-03**: User can use CLI commands `search`, `cite`, `facts`, `lesson`, `status`
- [ ] **ACCESS-04**: Other projects (CIM) can query via a read-only MCP server (`search`, `cite`, `facts`, `lesson`, `outline`, `status`) with bounded, paginated, UTF-8 responses, one server per corpus
- [ ] **ACCESS-05**: `cite` returns an evidence bundle: transcript window, frame path and deep link at `@mm:ss`
- [ ] **ACCESS-06**: A golden query set (incl. "desocupação procedure") runs via `kas eval` and returns cited facts with `@mm:ss`

### Full Course (COURSE)

- [ ] **COURSE-01**: Module 01 (6 lessons) is processed end to end as the first full slice
- [ ] **COURSE-02**: All 12 main modules (~149 lessons), Immersion classes 38 and 39, and ~20 bonus modules are assimilated, with videos kept
- [ ] **COURSE-03**: Registry counts reconcile against the rendered courses page (independent of the API), and every lesson has a terminal state
- [ ] **COURSE-04**: A hand-verified golden set of ~25 citations plays back correctly at `@mm:ss`, and low-confidence legal/figure facts go to a review list
- [ ] **COURSE-05**: `kas verify` passes on the full `learning` corpus

## v2 Requirements

### Migration & Other Corpora

- **MIGR-01**: `infonova` corpus migrated onto KAS; GTM consumes via MCP/CLI and renders unchanged (only after GTM's current runs finish)
- **MIGR-02**: `apex` corpus defined and assimilated (content and owner TBD)
- **MIGR-03**: Additional connectors (SharePoint, OneDrive, Google Drive, mail, Omie, ads, Takeout)

### Enrichment

- **ENRICH-01**: Frame OCR/VLM for on-screen-only content (only if golden set shows misses)
- **ENRICH-02**: ASR glossary biasing for names and legal terms
- **ENRICH-03**: Reranker; sqlite-vec once a corpus exceeds ~1e6 chunks
- **ENRICH-04**: Haiku Batch labeling for short items (behind preflight, estimate, cap, approval)

## Out of Scope

| Feature | Reason |
|---------|--------|
| Web/desktop UI | v1 is CLI + MCP only |
| Built-in chat / answer synthesis, audio overviews | Consumers (CIM etc.) do synthesis; KAS supplies cited facts |
| Knowledge graph / GraphRAG | No evidence of need at this scale |
| Writable MCP tools | Access layer is read-only by design |
| Separate vector DB server | FTS5 + numpy is enough at corpus scale |
| large-v3-turbo or forced language | Wrong on 6–18% of PT words; forcing `pt` translates English |
| Courses not shown on the user's courses page | Personal-use boundary |
| Cloud/paid processing by default | Local GPU first; paid only with approval |
| Rewriting or touching GTM live code/runs | Extract and generalize copies only |
| Auto-translation of content | Keep source language; cite verbatim |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|

**Coverage:**
- v1 requirements: 56 total
- Mapped to phases: 0
- Unmapped: 56 ⚠️

---
*Requirements defined: 2026-11-28*
*Last updated: 2026-11-28 after initial definition*
