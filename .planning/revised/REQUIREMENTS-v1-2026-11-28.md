# Requirements: KAS — Knowledge Assimilation

**Defined:** 2026-11-28
**Core Value:** Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.

**Generic engine:** Requirements describe generic capabilities. Named systems are first instances or examples, set in config and never hardcoded: Note5 (first client machine), DCS4 RTX 4090 (first GPU host), Curseduca (first connector), the Smart Academy course (first source, `learning` corpus), `course-auction` (first label schema), CIM (first consumer).

## v1 Requirements

### Setup & Configuration (SETUP)

- [ ] **SETUP-01**: User can install KAS on a CPU-only client machine with `uv` (light base, no torch) and run `kas --help` (first client: Note5)
- [ ] **SETUP-02**: User can install the GPU extra (`kas[gpu]`) on any GPU host in its own venv, without touching other environments on that host (first host: DCS4, venv derived from GTM's frozen working environment, GTM's live env untouched)
- [ ] **SETUP-03**: User can set the corpus root per machine (`--corpus-root` > `KAS_CORPUS_ROOT` > `~/.kas/config.yaml` > default `C:\KAS`) and override it per corpus
- [ ] **SETUP-04**: User can set the secrets dir per machine (`--secrets-dir` > `KAS_SECRETS_DIR` > `~/.kas/config.yaml` > default `~/.kas/secrets`); a missing secrets file is a clear error naming the expected path
- [ ] **SETUP-05**: User can declare any corpus in `corpora/<corpus>.yaml` (sources and their connectors, schema, noise rules, relative paths) and KAS resolves it with machine config (roots, secrets dir, GPU host) into one context with provenance of each setting (example: `corpora/learning.yaml`)
- [ ] **SETUP-06**: User can run `kas doctor` to check config, free space, secrets presence, ffmpeg, reachability of the GPU host set in machine config, and refusal of network-drive corpus roots
- [ ] **SETUP-07**: Secrets and session tokens never appear in logs, console output, ffmpeg output, or committed files (central redactor with tests)

### Core Store & Idempotency (CORE)

- [ ] **CORE-01**: User can create an empty corpus (`kas corpus init <corpus>`, e.g. `learning`) with its own SQLite DB (WAL) and blob repo
- [ ] **CORE-02**: Every source system is registered (`source_system`), and every run is recorded with heartbeat and an incremental cursor committed in the same transaction as its records
- [ ] **CORE-03**: Files are stored once in a SHA-256 content-addressed repo with dedup against everything held (one physical copy of each file, e.g. each video)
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

- [ ] **MEDIA-01**: A local video or audio file becomes mono 16 kHz Opus audio with SHA-256 and duration (ffprobe), on the client machine
- [ ] **MEDIA-02**: Keyframes are extracted (scene > 0.12 + 1 frame / 5 min, max width 1280, frame cap per hour) with `index.json` carrying `pts_time`, written last
- [ ] **MEDIA-03**: Audio is transcribed on a GPU worker with faster-whisper large-v3 (language auto-detect, VAD, word timestamps), storing language, language probability and quality flags (repeat, hallucination, low confidence)
- [ ] **MEDIA-04**: Recordings flagged as multi-speaker in corpus config are diarized (pyannote community-1) with a speaker per segment (example: Smart Academy immersion classes)
- [ ] **MEDIA-05**: Transcripts and companions (audio, frames, diarization) are registered as items with FTS5 content
- [ ] **MEDIA-06**: User gets a Markdown document per media item: transcript with frames inline at their timestamps, a derived output that is not double-indexed (example: `lesson.md` per course lesson)
- [ ] **MEDIA-07**: An audio/video offset fixture and a synthetic multi-hour file pass through the pipeline with timestamps within tolerance

### Remote GPU Workers (GPU)

- [ ] **GPU-01**: A client submits GPU jobs (transcribe, diarize, label, embed) to a single-worker GPU service on the host set in machine config and receives results; no host is hardcoded, and only audio and text cross the network (first host: DCS4, RTX 4090)
- [ ] **GPU-02**: Jobs are content-addressed (`job_key` = hash of kind, inputs, params, model version); resubmitting returns the same result without recomputing
- [ ] **GPU-03**: Only the client that owns a corpus writes its `kas.db`; GPU workers never open corpus DBs or repos
- [ ] **GPU-04**: The worker runs one heavy job at a time, fails closed if CUDA is unavailable, refuses work while a PAUSE flag or a foreign GPU process is active (example: GTM on DCS4), and records library/driver versions per job
- [ ] **GPU-05**: A worker killed mid-job resumes or reruns to exactly one result; a client sleeping or disconnecting (example: the Note5 laptop) does not lose jobs
- [ ] **GPU-06**: User can see the queue and job states with `kas gpu status`, and jobs from multiple corpora run one at a time in FIFO/priority order
- [ ] **GPU-07**: Query-time embedding is served synchronously by the GPU service; if unreachable, search degrades to FTS-only with an explicit flag

### Connectors (CONN)

- [ ] **CONN-01**: Sources plug in through one connector contract, chosen per source in corpus config: credentials come from a file in the secrets dir, access is read-only (GET/HEAD), and no connector ever asks for a password. v1 implements one connector, Curseduca (first source: Smart Academy course, using the user's session token); the contract is generalized further only when a second source needs it
- [ ] **CONN-02**: A connector takes only items inside the scope declared for the source (allowlist) (example: only courses shown on the user's Smart Academy courses page; class 43 excluded)
- [ ] **CONN-03**: A connector stages raw API responses before parsing, and fetches short-lived download metadata fresh per download; signed URLs are never persisted (example: Curseduca watch + video metadata)
- [ ] **CONN-04**: Media downloads resume after interruption and pass size, duration, decode and SHA-256 gates before replacing (example: Curseduca MP4 link with Range resume, HLS fallback)
- [ ] **CONN-05**: Free space is checked against a reserve before each item; download stops cleanly if short
- [ ] **CONN-06**: Requests follow the connector's pacing (default 1–2 concurrent, jittered pauses); expired auth (401) stops cleanly as `needs_auth` with a resume command; a CDN 403 refreshes metadata once then stops
- [ ] **CONN-07**: Each source item ends in an explicit terminal state (`processed`, `no_video`, `external_video`, `skipped_policy`, `failed`)

### Labeling (LABEL)

- [ ] **LABEL-01**: User can declare label schemas as data (`label/schemas/<name>.yaml`: prompt, JSON schema, routing, model)
- [ ] **LABEL-02**: A schema extracts each of its declared categories as cited facts (first schema: `course-auction`, extracting descr, summary, module/lesson, topics, concepts, legal_refs, procedures, checklists, figures_formulas, risks_warnings, tools_sites, examples_cases and CIM links)
- [ ] **LABEL-03**: Labeling uses the local model named in the schema (first: qwen3:14b) with schema-constrained output, explicit context limits, one retry on invalid output, then `label_failed`
- [ ] **LABEL-04**: Multi-hour transcripts are labeled in sections (map-reduce) without truncation
- [ ] **LABEL-05**: Relabeling is idempotent by (content hash, schema version, model, prompt hash)

### Search & Access (ACCESS)

- [ ] **ACCESS-01**: Transcripts are chunked from segments (1500 / overlap 200, with time map) and embedded with bge-m3 with item context from the source hierarchy (example: module/lesson)
- [ ] **ACCESS-02**: User can search a corpus with hybrid FTS5 (diacritics-insensitive, sanitized queries) + vector search fused by RRF; every hit carries the shared citation payload
- [ ] **ACCESS-03**: User can use CLI commands `search`, `cite`, `facts`, `item` (an item's Markdown document and metadata), `status`
- [ ] **ACCESS-04**: Any consumer project can query via a read-only MCP server (`search`, `cite`, `facts`, `item`, `outline`, `status`) with bounded, paginated, UTF-8 responses, one server per corpus (first consumer: CIM)
- [ ] **ACCESS-05**: `cite` returns an evidence bundle: transcript window, frame path and deep link at `@mm:ss`
- [ ] **ACCESS-06**: Each corpus has a golden query set run via `kas eval` that returns cited facts with `@mm:ss` (example: "desocupação procedure" on `learning`)

### First Corpus: Slice to Scale (SCALE)

- [ ] **SCALE-01**: A first slice of a source is processed end to end (connector → media → store) before scaling up (example: Smart Academy Module 01, 6 lessons)
- [ ] **SCALE-02**: A whole source is assimilated into its corpus, with originals kept (first corpus: `learning` = Smart Academy full course: 12 main modules (~149 lessons), Immersion classes 38 and 39, ~20 bonus modules)
- [ ] **SCALE-03**: Registry counts reconcile against an independent source of truth (not the connector's own API), and every item has a terminal state (example: the rendered Smart Academy courses page)
- [ ] **SCALE-04**: A hand-verified golden set of citations plays back correctly at `@mm:ss`, and low-confidence facts in categories the schema flags go to a review list (example: ~25 citations; legal/figure facts in `course-auction`)
- [ ] **SCALE-05**: `kas verify` passes on the full corpus (example: `learning`)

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
| Built-in chat / answer synthesis, audio overviews | Consumers (e.g. CIM) do synthesis; KAS supplies cited facts |
| Knowledge graph / GraphRAG | No evidence of need at this scale |
| Writable MCP tools | Access layer is read-only by design |
| Separate vector DB server | FTS5 + numpy is enough at corpus scale |
| large-v3-turbo or forced language | Wrong on 6–18% of PT words; forcing `pt` translates English |
| Source items outside the user's own access scope (e.g. courses not shown on the user's Smart Academy courses page) | Personal-use boundary |
| Cloud/paid processing by default | Local GPU first; paid only with approval |
| Rewriting or touching GTM live code/runs | Extract and generalize copies only |
| Auto-translation of content | Keep source language; cite verbatim |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| SETUP-01 | Phase 1 | Pending |
| SETUP-02 | Phase 3 | Pending |
| SETUP-03 | Phase 1 | Pending |
| SETUP-04 | Phase 1 | Pending |
| SETUP-05 | Phase 1 | Pending |
| SETUP-06 | Phase 1 | Pending |
| SETUP-07 | Phase 1 | Pending |
| CORE-01 | Phase 2 | Pending |
| CORE-02 | Phase 2 | Pending |
| CORE-03 | Phase 2 | Pending |
| CORE-04 | Phase 2 | Pending |
| CORE-05 | Phase 2 | Pending |
| CORE-06 | Phase 2 | Pending |
| CORE-07 | Phase 2 | Pending |
| CITE-01 | Phase 2 | Pending |
| CITE-02 | Phase 2 | Pending |
| CITE-03 | Phase 2 | Pending |
| CITE-04 | Phase 2 | Pending |
| CITE-05 | Phase 2 | Pending |
| MEDIA-01 | Phase 3 | Pending |
| MEDIA-02 | Phase 3 | Pending |
| MEDIA-03 | Phase 3 | Pending |
| MEDIA-04 | Phase 7 | Pending |
| MEDIA-05 | Phase 3 | Pending |
| MEDIA-06 | Phase 3 | Pending |
| MEDIA-07 | Phase 3 | Pending |
| GPU-01 | Phase 3 | Pending |
| GPU-02 | Phase 3 | Pending |
| GPU-03 | Phase 3 | Pending |
| GPU-04 | Phase 3 | Pending |
| GPU-05 | Phase 6 | Pending |
| GPU-06 | Phase 6 | Pending |
| GPU-07 | Phase 5 | Pending |
| CONN-01 | Phase 4 | Pending |
| CONN-02 | Phase 4 | Pending |
| CONN-03 | Phase 4 | Pending |
| CONN-04 | Phase 4 | Pending |
| CONN-05 | Phase 4 | Pending |
| CONN-06 | Phase 4 | Pending |
| CONN-07 | Phase 4 | Pending |
| LABEL-01 | Phase 5 | Pending |
| LABEL-02 | Phase 5 | Pending |
| LABEL-03 | Phase 5 | Pending |
| LABEL-04 | Phase 5 | Pending |
| LABEL-05 | Phase 5 | Pending |
| ACCESS-01 | Phase 5 | Pending |
| ACCESS-02 | Phase 5 | Pending |
| ACCESS-03 | Phase 5 | Pending |
| ACCESS-04 | Phase 5 | Pending |
| ACCESS-05 | Phase 5 | Pending |
| ACCESS-06 | Phase 5 | Pending |
| SCALE-01 | Phase 4 | Pending |
| SCALE-02 | Phase 7 | Pending |
| SCALE-03 | Phase 7 | Pending |
| SCALE-04 | Phase 7 | Pending |
| SCALE-05 | Phase 7 | Pending |

**Coverage:**
- v1 requirements: 56 total
- Mapped to phases: 56
- Unmapped: 0 ✓

---
*Requirements defined: 2026-11-28*
*Last updated: 2026-11-28 after roadmap revision (generic engine wording; COURSE-* renamed SCALE-*)*
