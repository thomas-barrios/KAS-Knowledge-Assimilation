# Roadmap: KAS — Knowledge Assimilation

## Overview

KAS is a generic assimilation engine. It goes from an empty repo to a first corpus assimilated at scale in seven phases. First comes a configurable scaffold. Next, an idempotent core store with the citation contract built into its schema. Then a media pipeline whose GPU work runs on remote GPU workers, and a read-only connector contract proven early by its first connector on a first slice of a source. Labeling, search and CLI/MCP access follow, so any consumer project can query cited facts. The GPU queue is then hardened for long unattended runs. The last phase assimilates the first corpus at scale and verifies it against an independent count and a hand-checked citation set.

**Generic engine, cited examples:** Nothing source-, schema- or machine-specific is hardcoded; hosts, connectors, schemas and corpora come from config. The named systems below are first instances only: Note5 (first client), DCS4 RTX 4090 (first GPU host), Curseduca (first connector), the Smart Academy course (first source, `learning` corpus), `course-auction` (first label schema) and CIM (first consumer).

**Numbering note:** GSD tooling treats `Phase 0` as a reserved placeholder, so the PLAN.md phases 0–6 are renumbered 1–7 here (GSD Phase N = PLAN.md Phase N−1). The order and scope follow the research structure. Remote GPU dispatch moves into Phase 3, and Phase 6 covers only queue hardening.

## Phases

**Phase Numbering:**

*   Integer phases (1, 2, 3): Planned milestone work
*   Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

*   **Phase 1: Scaffold & Configuration** - Installable `kas` CLI with per-machine corpus/secrets/GPU-host resolution, corpus YAML, `kas doctor`, and a central redactor
*   **Phase 2: Core Store & Citation Contract** - Per-corpus SQLite + SHA-256 repo with ledger-driven idempotency, `kas verify`, and segment-ID citations enforced at ingest
*   **Phase 3: Media Pipeline & Remote GPU Workers** - Local media becomes audio, keyframes, a remotely transcribed transcript, FTS items and a Markdown document per item, with minimal single-job dispatch to the configured GPU host
*   **Phase 4: Connectors** - One read-only, paced, resumable connector contract; first connector (Curseduca) processes a first slice of its source end to end
*   **Phase 5: Label, Search & Access** - Schema-driven cited facts, hybrid search, and CLI + read-only MCP so any consumer gets cited answers at `@mm:ss`
*   **Phase 6: GPU Queue Hardening** - Crash-, sleep- and multi-corpus-safe GPU queue with `kas gpu status`
*   **Phase 7: First Corpus at Scale & Verification** - A whole source assimilated, multi-speaker recordings diarized, counts reconciled against an independent source, and hand-verified citations

## Phase Details

### Phase 1: Scaffold & Configuration

**Goal**: User can install KAS on any machine, and every command resolves one consistent corpus, path, secrets and GPU-host context from flags, env, machine config or defaults, with no secret ever leaking  
**Depends on**: Nothing (first phase)  
**Requirements**: SETUP-01, SETUP-03, SETUP-04, SETUP-05, SETUP-06, SETUP-07  
**Success Criteria** (what must be TRUE):

1.  On a CPU-only client (first: Note5), a `uv` install of the light base (no torch) succeeds and `kas --help` lists the commands
2.  For any corpus declared in `corpora/<corpus>.yaml` (example: `corpora/learning.yaml`), user can see the resolved corpus root, secrets dir and GPU host with the source of each setting (flag, env, machine config, default), and a per-corpus root override in `~/.kas/config.yaml` takes effect
3.  `kas doctor` reports config, free space on the corpus volume, secrets presence, ffmpeg and reachability of the GPU host set in machine config (first: DCS4), and refuses a network-drive corpus root
4.  A missing secrets file fails with a clear error naming the expected path, never a prompt; seeded fake tokens never appear in logs, console output or captured ffmpeg output (redactor tests pass)

**Plans**: TBD

### Phase 2: Core Store & Citation Contract

**Goal**: An empty corpus exists with an idempotent, self-verifying store, and the citation contract (segment IDs, integer ms, verified quotes) is enforced before any media or labels exist  
**Depends on**: Phase 1  
**Requirements**: CORE-01, CORE-02, CORE-03, CORE-04, CORE-05, CORE-06, CORE-07, CITE-01, CITE-02, CITE-03, CITE-04, CITE-05  
**Success Criteria** (what must be TRUE):

1.  `kas corpus init <corpus>` (example: `learning`) creates its own `kas.db` (WAL) and blob repo under the resolved root, and the source system and every run (with heartbeat and cursor) are recorded
2.  Storing the same file twice keeps one physical copy. Rerunning a stage on unchanged input gives identical row counts. Changing a stage version or input reruns only that stage, and a second concurrent run is blocked by a lock
3.  `kas verify` passes on the corpus and fails when a blob is corrupted or when ledger, outputs, durations, coverage or FTS disagree
4.  With a fixture transcript stored as versioned segments (stable IDs, integer `start_ms`/`end_ms`), a fact that cites segment IDs gets its times from the system and is accepted. A fact with a non-verbatim quote, an unsupported number or an out-of-range span is stored `rejected` and hidden by default
5.  A fact's frame resolves to the latest keyframe at or before `start_ms` within the stated tolerance (else none), and re-transcribing the item marks its facts `stale`

**Plans**: TBD

### Phase 3: Media Pipeline & Remote GPU Workers

**Goal**: A local video on the client becomes audio, keyframes, a transcript produced on a remote GPU worker, registered searchable items and a Markdown document, with GPU work dispatched to the host set in machine config without disturbing other workloads on that host  
**Depends on**: Phase 2  
**Requirements**: SETUP-02, MEDIA-01, MEDIA-02, MEDIA-03, MEDIA-05, MEDIA-06, MEDIA-07, GPU-01, GPU-02, GPU-03, GPU-04  
**Success Criteria** (what must be TRUE):

1.  A local MP4 on the client yields mono 16 kHz Opus audio (SHA-256, duration), keyframes with `index.json`, and a large-v3 transcript from the GPU worker set in machine config (first: DCS4) with language, language probability and quality flags. All of these are registered as items, and a spoken phrase returns an FTS hit
2.  User can open the Markdown document for that video (example: `lesson.md` for a course lesson) and see the transcript with frames inline at their timestamps
3.  Resubmitting an identical job returns the same result without recomputing; only audio and text cross the network, and the GPU host never opens `kas.db` or the repo
4.  The GPU worker runs from its own venv and leaves the host's other environments untouched (on DCS4: derived from GTM's frozen environment). It runs one heavy job at a time, refuses work when CUDA is unavailable, a PAUSE flag is set or a foreign process holds the GPU (example: GTM), and records library/driver versions per job
5.  The audio/video offset fixture and a synthetic multi-hour file pass through the pipeline with timestamps within the stated tolerance

**Plans**: TBD  
**Research**: Needed. Topics for the first GPU host (DCS4): environment freeze (GTM `pip freeze`, driver, Python minor, CUDA tag), interactive Scheduled Task worker, firewall/port test. Generic: pyannote in-memory decode, faster-whisper multi-window language detection. A transport spike in the first days decides HTTP gpud vs SMB-spool fallback.

### Phase 4: Connectors

**Goal**: Sources plug in through one read-only, paced, resumable connector contract, and the first connector (Curseduca, for the Smart Academy course) pulls a first slice of its source with the user's own session and processes it end to end  
**Depends on**: Phase 2 (connector work can run in parallel with late Phase 3; the first-slice end-to-end criterion also needs Phase 3)  
**Requirements**: CONN-01, CONN-02, CONN-03, CONN-04, CONN-05, CONN-06, CONN-07, SCALE-01  
**Success Criteria** (what must be TRUE):

1.  A source in corpus config names its connector and scope. The connector reads credentials from a file in the secrets dir, uses GET/HEAD only, never asks for a password, stages raw responses before parsing, and takes only in-scope items (example: Curseduca lists only the courses shown on the user's courses page, class 43 excluded)
2.  A media download resumes after interruption and is accepted only after size, duration, decode and SHA-256 gates, and short free space stops cleanly before the item (example: Curseduca MP4 link with Range resume, HLS fallback)
3.  Expired auth stops the run cleanly as `needs_auth` with a resume command, and a CDN 403 refreshes metadata once then stops. Requests stay within the connector's pacing (default 1–2 concurrent, jittered pauses), and tokens and signed URLs never appear in logs or stored files
4.  Every item in the first slice ends in an explicit terminal state, and each item with video has audio, transcript, frames, items and a Markdown document (example: all 6 Smart Academy Module 01 lessons)

**Plans**: TBD  
**Research**: Needed. Topics: minimal connector contract shape (generalize further only when a second source needs it). For the first connector (Curseduca): token capture method and lifetime, BFF response shape, Bunny token and IP-binding behaviour, HLS vs MP4 spike on 3 lessons plus one immersion.

### Phase 5: Label, Search & Access

**Goal**: Any consumer project (first: CIM) can search a corpus and get verified, cited facts with `@mm:ss` through the CLI and a read-only MCP server  
**Depends on**: Phase 3, Phase 4  
**Requirements**: LABEL-01, LABEL-02, LABEL-03, LABEL-04, LABEL-05, ACCESS-01, ACCESS-02, ACCESS-03, ACCESS-04, ACCESS-05, ACCESS-06, GPU-07  
**Success Criteria** (what must be TRUE):

1.  User can label assimilated items with a YAML-declared schema (example: `course-auction`) on the local model it names (first: qwen3:14b), and every schema category comes out as cited facts. Invalid output retries once, then becomes `label_failed`. A multi-hour transcript is labeled in sections without truncation, and relabeling unchanged input does nothing
2.  `kas search` returns hybrid FTS5 + bge-m3 results fused by RRF, where accented and unaccented queries both match and malformed queries do not error. Every hit carries the citation payload, and with the GPU worker unreachable the results come back FTS-only with an explicit degraded flag
3.  `kas cite` returns an evidence bundle (transcript window, frame path, deep link at `@mm:ss`), and `kas facts`, `kas item` and `kas status` work
4.  A consumer session (example: CIM) queries the per-corpus read-only MCP server (`search`, `cite`, `facts`, `item`, `outline`, `status`) and gets bounded, paginated UTF-8 responses, including for an accented query on Windows
5.  `kas eval` runs the corpus's golden query set, and each golden query returns cited facts with `@mm:ss` (example: "desocupação procedure" on `learning`)

**Plans**: TBD  
**Research**: Needed. Topics: local label model for the first schema on Portuguese legal text (qwen3:14b vs successor), long-transcript sectioning and context window, MCP 2.x API details, bge-m3 `num_ctx`.

### Phase 6: GPU Queue Hardening

**Goal**: The remote GPU queue survives worker crashes, client sleep and multiple corpora, so long unattended runs never lose or duplicate jobs  
**Depends on**: Phase 5  
**Requirements**: GPU-05, GPU-06  
**Success Criteria** (what must be TRUE):

1.  Killing the worker mid-job and restarting it (including after a GPU host reboot) yields exactly one result for that job
2.  The client sleeping or disconnecting mid-batch (example: the Note5 laptop) loses no jobs; results are collected when it reconnects
3.  `kas gpu status` shows the queue and each job's state
4.  Jobs submitted from two corpora run one at a time in FIFO/priority order

**Plans**: TBD

### Phase 7: First Corpus at Scale & Verification

**Goal**: A whole source is assimilated into its corpus, reconciled against an independent source of truth, and backed by citations proven by hand (first corpus: `learning`, the full Smart Academy course)  
**Depends on**: Phase 4, Phase 5, Phase 6  
**Requirements**: MEDIA-04, SCALE-02, SCALE-03, SCALE-04, SCALE-05  
**Success Criteria** (what must be TRUE):

1.  Every in-scope item of the source is assimilated with originals kept, and free disk space is re-checked before each item (example: Smart Academy's 12 main modules (~149 lessons), Immersion classes 38 and 39, and ~20 bonus modules)
2.  Recordings flagged as multi-speaker show a speaker on every transcript segment (example: immersion classes)
3.  Registry counts match an independent source of truth, checked without the connector's API, and every item has a terminal state (example: the rendered courses page)
4.  A hand-verified golden citation set plays back at the right `@mm:ss`, and low-confidence facts in schema-flagged categories appear in a review list (example: ~25 citations; legal/figure facts)
5.  `kas verify` passes on the full corpus (example: `learning`)

**Plans**: TBD  
**Research**: Needed. Topics: speaker counts in multi-speaker recordings (example: immersions), multi-hour memory and time, map-reduce labeling at scale.

## Progress

**Execution Order:**  
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7 (Phase 4 can start once Phase 2 is done and run in parallel with late Phase 3)

| Phase | Plans Complete | Status | Completed |
| --- | --- | --- | --- |
| 1\. Scaffold & Configuration | 0/TBD | Not started | \- |
| 2\. Core Store & Citation Contract | 0/TBD | Not started | \- |
| 3\. Media Pipeline & Remote GPU Workers | 0/TBD | Not started | \- |
| 4\. Connectors | 0/TBD | Not started | \- |
| 5\. Label, Search & Access | 0/TBD | Not started | \- |
| 6\. GPU Queue Hardening | 0/TBD | Not started | \- |
| 7\. First Corpus at Scale & Verification | 0/TBD | Not started | \- |
