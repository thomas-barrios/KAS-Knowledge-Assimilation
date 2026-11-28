# Requirements: KAS — Knowledge Assimilation

**Defined:** 2026-11-28 (v2, from scratch — fast-first; v1 archived in `revised/`)
**Core Value:** Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.

**Approach:** KAS is a generic engine. v1 starts on the first run host (DCS4) with GTM's working tooling copied into KAS (minimal changes, GTM untouched) and reaches a searchable first corpus fast. Generalization comes incrementally in later phases. Examples (Smart Academy, Curseduca, DCS4, CIM, `course-auction`) are first instances, set in config, never hardcoded.

## v1 Requirements

### Bootstrap (BOOT)

- [ ] **BOOT-01**: KAS repo is checked out on the run host (first: DCS4) and `kas --help` runs using the host's existing GTM Python environment, without modifying GTM's env or code
- [ ] **BOOT-02**: GTM scripts needed for v1 are copied into KAS (not referenced in place), with an extraction log recording source path and GTM commit/date for each
- [ ] **BOOT-03**: Copied scripts read paths and corpus from config instead of GTM constants; they write to a KAS corpus DB, never to GTM's DB or repo
- [ ] **BOOT-04**: Corpus root is set per machine (`--corpus-root` > `KAS_CORPUS_ROOT` > `~/.kas/config.yaml` > default `C:\KAS`; on DCS4 e.g. `D:\KAS`), with a per-corpus override
- [ ] **BOOT-05**: Secrets dir is set per machine (`--secrets-dir` > `KAS_SECRETS_DIR` > `~/.kas/config.yaml` > default `~/.kas/secrets`); a missing secrets file is a clear error naming the expected path
- [ ] **BOOT-06**: A corpus is declared in `corpora/<corpus>.yaml` and created with `kas corpus init <corpus>` (own SQLite DB + SHA-256 blob repo); first: `learning`
- [ ] **BOOT-07**: `kas doctor` reports config sources, free space on the corpus volume, secrets presence, ffmpeg, CUDA and Ollama models
- [ ] **BOOT-08**: Tokens and secrets never appear in logs, console, ffmpeg output or commits (redaction applied to every log sink)

### Source Fetch (FETCH)

- [ ] **FETCH-01**: User provides a session token file in the secrets dir; the first connector (Curseduca) uses it read-only and never asks for a password
- [ ] **FETCH-02**: Connector lists the source's items and takes only what the user's view shows (first: courses on the user's Smart Academy courses page; class 43 excluded)
- [ ] **FETCH-03**: Raw API responses are staged before parsing; item metadata is fetched fresh per download (signed URLs never persisted)
- [ ] **FETCH-04**: Videos download with resume and pass size, duration and SHA-256 checks before being accepted into the repo (one physical copy)
- [ ] **FETCH-05**: Requests are paced (1–2 concurrent, pauses); 401 stops cleanly with a resume hint; free space is re-checked before each download
- [ ] **FETCH-06**: Every item ends in an explicit state (`processed`, `no_video`, `skipped_policy`, `failed`) and reruns skip completed items

### Media (MEDIA)

- [ ] **MEDIA-01**: A video becomes mono 16 kHz Opus audio with SHA-256 and duration (copied `takeout_audio.py`)
- [ ] **MEDIA-02**: Keyframes are extracted (scene > 0.12 + 1 frame / 5 min, max width 1280) with `index.json` timestamps written last
- [ ] **MEDIA-03**: Audio is transcribed with faster-whisper large-v3 (language auto-detect, VAD, word timestamps) on the run host's GPU (copied `transcribe.py`)
- [ ] **MEDIA-04**: Recordings flagged multi-speaker are diarized (copied `diarize.py`; first: immersion classes)
- [ ] **MEDIA-05**: Transcripts and companions are registered as items with FTS5 content (copied `register.py`, `frames_repo.py`)
- [ ] **MEDIA-06**: Each item gets a Markdown document with the transcript and frames inline at their timestamps (first: `lesson.md`)

### Citation (CITE)

- [ ] **CITE-01**: Transcripts are stored as segments with stable segment IDs and integer `start_ms`/`end_ms`
- [ ] **CITE-02**: Facts carry `{id, text, quote, seg_ids, item_id, start_ms, end_ms, frame_ref?}`; the label model cites segment IDs and the system resolves times
- [ ] **CITE-03**: A fact whose quote is not found in its cited segments is rejected and hidden by default

### Labels & Search (LABEL)

- [ ] **LABEL-01**: Label schemas are declared as data (`label/schemas/<name>.yaml`: prompt, JSON schema, model); first: `course-auction`
- [ ] **LABEL-02**: Items are labeled with the local model (first: qwen3:14b) via adapted `describe.py`, with schema-valid output, one retry, then `label_failed`
- [ ] **LABEL-03**: Long transcripts are labeled in sections without truncation
- [ ] **LABEL-04**: Transcripts are chunked and embedded (bge-m3, copied `embed.py`)
- [ ] **LABEL-05**: Search combines FTS5 (accent-insensitive) and vectors; every hit carries a citation (`item`, `@mm:ss`, quote, frame)

### Access (ACCESS)

- [ ] **ACCESS-01**: CLI commands `search`, `cite`, `facts`, `item`, `status` work on a corpus
- [ ] **ACCESS-02**: A read-only MCP server per corpus exposes `search`, `cite`, `facts`, `item` to consumer projects (first: CIM) with bounded UTF-8 responses
- [ ] **ACCESS-03**: A golden query set per corpus runs via `kas eval` (first: "desocupação procedure" returns cited facts at `@mm:ss`)

### First Corpus at Scale (SCALE)

- [ ] **SCALE-01**: A first slice is processed end to end (first: Smart Academy Module 01, 6 lessons)
- [ ] **SCALE-02**: The whole first source is assimilated with videos kept (first: 12 main modules ~149 lessons, immersions 38 and 39, ~20 bonus modules)
- [ ] **SCALE-03**: Item counts reconcile against the source's own view (rendered courses page), and every item has a terminal state
- [ ] **SCALE-04**: `kas verify` checks blob hashes, transcript coverage and FTS parity, and passes on the full corpus
- [ ] **SCALE-05**: ~25 citations are spot-checked by hand and play back correctly at `@mm:ss`

### Generalization (GEN) — incremental, after the first corpus works

- [ ] **GEN-01**: Core is extracted from the copied scripts (corpus context, stage ledger with version + input fingerprint, migrations), and the first corpus rebuilds identically on it
- [ ] **GEN-02**: GPU work is split into DB-free kernels behind an executor, so stages can run locally or on another host
- [ ] **GEN-03**: Any client machine (e.g. Note5) submits GPU jobs to a configured GPU host (e.g. DCS4); jobs are content-addressed and idempotent; only the corpus-owner machine writes the DB
- [ ] **GEN-04**: The GPU host runs one heavy job at a time across corpora, refuses work while a PAUSE flag or a foreign GPU job (e.g. GTM) is active, and survives worker crashes and client sleep
- [ ] **GEN-05**: A generic connector contract (credentials, scope allowlist, raw staging, pacing, auth-expiry stop, download gates, item states) is extracted, with Curseduca as its first instance
- [ ] **GEN-06**: Citation verification is hardened (numeric grounding, frame tolerance, `stale` on re-transcription)
- [ ] **GEN-07**: KAS runs on a second machine with only machine config changed

## v2 Requirements

- **MIGR-01**: `infonova` corpus migrated onto KAS; GTM consumes via MCP/CLI (only after GTM's current runs finish)
- **MIGR-02**: `apex` corpus (content and owner TBD)
- **MIGR-03**: More connectors (SharePoint, OneDrive, Google Drive, mail, Omie, ads, Takeout)
- **ENRICH-01**: Frame OCR/VLM; ASR glossary biasing; reranker; sqlite-vec at ~1e6 chunks
- **ENRICH-02**: Haiku Batch labeling for short items (behind preflight, estimate, cap, approval)

## Out of Scope

| Feature | Reason |
|---------|--------|
| Up-front refactor / framework before the first corpus works | Fast-first: copy working GTM tooling, generalize incrementally |
| Modifying GTM's live code, env or runs | Copy only; GTM keeps running |
| Web/desktop UI, built-in chat, writable MCP tools | v1 is CLI + read-only MCP |
| large-v3-turbo or forced language | Wrong on 6–18% of PT words; forcing `pt` translates English |
| Items not shown in the user's own view of a source | Personal-use boundary |
| Cloud/paid processing by default | Local GPU first; paid only with approval |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| BOOT-01 | Phase 1 | Pending |
| BOOT-02 | Phase 1 | Pending |
| BOOT-03 | Phase 1 | Pending |
| BOOT-04 | Phase 1 | Pending |
| BOOT-05 | Phase 1 | Pending |
| BOOT-06 | Phase 1 | Pending |
| BOOT-07 | Phase 1 | Pending |
| BOOT-08 | Phase 1 | Pending |
| FETCH-01 | Phase 2 | Pending |
| FETCH-02 | Phase 2 | Pending |
| FETCH-03 | Phase 2 | Pending |
| FETCH-04 | Phase 2 | Pending |
| FETCH-05 | Phase 2 | Pending |
| FETCH-06 | Phase 2 | Pending |
| MEDIA-01 | Phase 2 | Pending |
| MEDIA-02 | Phase 2 | Pending |
| MEDIA-03 | Phase 2 | Pending |
| MEDIA-04 | Phase 4 | Pending |
| MEDIA-05 | Phase 2 | Pending |
| MEDIA-06 | Phase 2 | Pending |
| CITE-01 | Phase 3 | Pending |
| CITE-02 | Phase 3 | Pending |
| CITE-03 | Phase 3 | Pending |
| LABEL-01 | Phase 3 | Pending |
| LABEL-02 | Phase 3 | Pending |
| LABEL-03 | Phase 3 | Pending |
| LABEL-04 | Phase 3 | Pending |
| LABEL-05 | Phase 3 | Pending |
| ACCESS-01 | Phase 3 | Pending |
| ACCESS-02 | Phase 3 | Pending |
| ACCESS-03 | Phase 3 | Pending |
| SCALE-01 | Phase 2 | Pending |
| SCALE-02 | Phase 4 | Pending |
| SCALE-03 | Phase 4 | Pending |
| SCALE-04 | Phase 4 | Pending |
| SCALE-05 | Phase 4 | Pending |
| GEN-01 | Phase 5 | Pending |
| GEN-02 | Phase 5 | Pending |
| GEN-03 | Phase 6 | Pending |
| GEN-04 | Phase 6 | Pending |
| GEN-05 | Phase 7 | Pending |
| GEN-06 | Phase 5 | Pending |
| GEN-07 | Phase 7 | Pending |

**Coverage:**
- v1 requirements: 43 total
- Mapped to phases: 43
- Unmapped: 0

---
*Requirements defined: 2026-11-28*
*Last updated: 2026-11-28 after roadmap creation (traceability mapped)*
