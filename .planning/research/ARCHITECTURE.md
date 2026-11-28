# Architecture Research

**Domain:** Local-first knowledge assimilation engine (connectors -> staged raw -> records -> content-addressed blob repo -> media processing -> labeling -> embeddings -> CLI/MCP), one SQLite DB + blob repo per corpus, orchestrated from a GPU-less laptop (Note5) with GPU stages executed on a remote RTX 4090 (DCS4)
**Researched:** 2026-11-28
**Confidence:** MEDIUM-HIGH. HIGH on the SQLite single-writer rule (official docs) and on the stage/ledger/CAS patterns (long-established practice, proven in GTM). MEDIUM on the remote spool protocol details (designed here from standard patterns; Windows/SMB behaviour needs a spike). LOW on Python 3.13 wheel availability for the GPU stack on DCS4 (not verified; see Open Questions).

## Standard Architecture

Systems of this kind (ETL-for-knowledge, "personal data lake", RAG ingestion pipelines) converge on the same shape: **pluggable connectors feed an idempotent, ledger-driven stage pipeline; everything lands in a content-addressed store plus one relational index; heavy compute is isolated behind a job boundary; reads go through a thin access layer.** KAS's 8-stage GTM standard already is this shape. The new architectural problem KAS adds is that the **data lives on the client (Note5) while the GPU lives elsewhere (DCS4)**. The recommendation below resolves that with one hard rule:

> **Single-writer rule:** `kas.db` and the blob repo are only ever opened by processes running on the machine that owns the corpus. The GPU machine never touches them. GPU work crosses the machine boundary only as small, content-addressed *job bundles* (inputs out, results back), and results are ingested by the owner machine in its own transaction.

SQLite's own docs state that a database on a network filesystem is "at the user's risk" and can corrupt; WAL needs shared memory and so requires all connections on the same host. That makes "DCS4 mounts the corpus and writes to the DB" a non-starter, and it is the reason for the job-bundle design.

### System Overview

```
 NOTE5 (corpus owner; orchestrator; no GPU)                         DCS4 (RTX 4090; compute only)
┌──────────────────────────────────────────────────────────┐       ┌──────────────────────────────────┐
│ ACCESS      kas CLI                MCP server (read-only) │       │ GPU WORKER (resident, 1 job/time)│
│             search | cite | facts | lesson | run | verify │       │  poll spool -> claim -> run kernel│
├──────────────────────────────────────────────────────────┤       │  -> write result -> marker last   │
│ ORCHESTRATION                                             │       │                                   │
│  Stage runner: selects work units from the ledger,        │       │  KERNELS (pure, DB-free):         │
│  runs LOCAL stages in-process, submits GPU stages via     │       │   transcribe (faster-whisper)     │
│  Executor, collects + ingests results                     │       │   diarize (pyannote)              │
│   Executor = LocalExecutor | RemoteSpoolExecutor          │       │   label (LLM)  embed (bge-m3)     │
├───────────────┬────────────────┬─────────────────────────┤       │  GPU guard: foreign GPU procs,    │
│ CONNECTORS    │ MEDIA (CPU)    │ LABEL / EMBED / SEARCH  │       │  PAUSE flag, free VRAM            │
│  curseduca    │  audio (Opus)  │  engine + schemas/*.yaml │       └───────────────▲──────────────────┘
│  (read-only)  │  keyframes     │  chunker, fact verifier  │                       │
│  + base proto │  lesson.md     │  hybrid FTS5 + vectors   │        SPOOL (hosted ON DCS4, mounted by
├───────────────┴────────────────┴─────────────────────────┤        Note5 as a path; Note5 always initiates)
│ CORE  config/context | db+migrations | registry | runs+cursors   ──► cas/  jobs/<key>/request.json
│       stage ledger | blob repo (SHA-256) | items/content/FTS | noise ◄── results/<key>/..., RESULT.json
├──────────────────────────────────────────────────────────┤
│ STORAGE  <corpus_root>/<corpus>/ kas.db | raw/<system>/ | media/ | repo/ | logs/ | .locks/           │
└──────────────────────────────────────────────────────────┘
 Machine config (~/.kas/config.yaml) + secrets dir (~/.kas/secrets) are per machine, outside repo and corpus.
 corpora/<corpus>.yaml is in the code repo: portable, relative paths, says WHAT; machine config says WHERE.
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| `config` / `CorpusContext` | Resolve corpus root, secrets dir, GPU endpoint, tool paths from CLI > env > machine config > default; load `corpora/<name>.yaml`; expose one immutable context object with paths and provenance of each value | Small hand-rolled resolver or pydantic-settings; built once at CLI/MCP entry, passed everywhere. No other module reads env vars or builds paths |
| `core.db` | Schema, migrations (`PRAGMA user_version` + numbered SQL files), WAL, one-writer discipline, read-only connection factory for access layer | `sqlite3` stdlib; FTS5 external-content tables |
| `core.repo` | SHA-256 blob store: put (stream, hash, atomic rename), dedup, get, verify, relative-path layout `repo/ab/cd/<sha256>` | Pure filesystem; no DB dependency for put/get so it is testable alone; DB `blobs` table is the index |
| `core.registry` | `source_system` rows, `items` upsert by `(source_system_id, external_id)`, companion links, content rows and FTS sync, noise rules | SQL + small DAOs |
| `core.runs` / cursors / ledger | `runs` rows with heartbeat, `cursors` per (system, stream), `stage_ledger` per (unit, stage) with version + input fingerprint + status | The resumability backbone, see Pattern 2 |
| `pipeline` | Declarative stage definitions (name, version, requires, executor), work-unit selection, run loop, locks, detach/log, throttling | Plain Python; deliberately not Airflow/Prefect/Celery |
| `connectors` | Discover, stage raw (atomic write), parse to records, fetch files. Read-only HTTP wrapper (GET/HEAD only; anything else is a guard failure). Handle 401 as clean stop | One module per source behind a small `Connector` protocol |
| `media` (CPU side) | ffprobe, Opus audio extraction, keyframes + `index.json` (marker last), `lesson.md` renderer, transcript registration | ffmpeg subprocess; renderers are pure functions of (transcript, frame index) |
| `media.kernels` / `label.kernels` / `embed.kernels` (GPU side) | Compute only: `(input files, params) -> output files`. No DB, no config lookups, no network to Note5 | Extracted from GTM `transcribe.py`, `diarize.py`, `describe.py`, `embed.py` after stripping DB access |
| `gpu.client` (Note5) | Build job bundle, push missing CAS inputs, publish request, poll, pull + verify results, mirror job state in `gpu_jobs` table | `RemoteSpoolExecutor`; transport = filesystem ops on a mounted path (see Remote GPU Dispatch) |
| `gpu.worker` (DCS4) | Resident loop: claim next job, enforce one-heavy-job-at-a-time, heartbeat, run kernel, write results, marker last, purge caches | One process, local disk only, own tiny state files; started by Scheduled Task |
| `label` | Engine (prompt assembly, long-transcript sectioning, JSON-schema validation/repair, fact verification) + `schemas/*.yaml` | Engine on Note5 assembles requests; LLM call executes on DCS4 as a GPU job (or paid batch provider behind a preflight gate) |
| `search` | Chunking (1500/200 with time maps), embedding storage, hybrid retrieval (BM25 + vector, reciprocal rank fusion) | Brute-force cosine over float32 BLOBs (see Scalability) |
| `access` | CLI commands and MCP server, both thin over a shared `services` layer (`search`, `cite`, `facts`, `lesson`) | MCP Python SDK over stdio; read-only DB connection |

## Recommended Project Structure

Single installable Python package with optional dependency groups, so Note5 installs the light set and DCS4 installs the GPU set from the same repo and the same protocol version.

```
KAS-Knowledge-Assimilation/
├── pyproject.toml              # extras: [gpu] (faster-whisper, pyannote, torch), [mcp]
├── CLAUDE.md  ARCHITECTURE.md
├── corpora/                    # learning.yaml, infonova.yaml, apex.yaml  (WHAT; portable; committed)
├── migrations/                 # 0001_core.sql, 0002_media.sql, ... (applied by core.db)
├── src/kas/
│   ├── config/                 # resolver, CorpusContext, provenance, `kas config show`, `kas doctor`
│   ├── core/                   # db, repo, registry, runs, cursors, ledger, noise, verify
│   ├── pipeline/               # Stage protocol, selector, runner, locks, executors (local, remote)
│   ├── connectors/
│   │   ├── base.py             # Connector protocol, read-only HTTP guard, rate limiter, 401 handling
│   │   └── curseduca/
│   ├── media/                  # CPU: probe, audio, frames, lesson_md, register
│   ├── kernels/                # DB-free compute: transcribe, diarize, llm_label, embed (import-guarded; need [gpu])
│   ├── gpu/
│   │   ├── protocol.py         # job request/result schema, job_key derivation, version constants (shared)
│   │   ├── client.py           # Note5 side
│   │   └── worker.py           # DCS4 side
│   ├── label/                  # engine, schemas/*.yaml (course-auction.yaml, gtm-sales.yaml)
│   ├── search/                 # chunker, embed store, hybrid retrieval
│   └── access/                 # cli.py, mcp_server.py, services/
└── tests/                      # fake spool dir + fake kernels make the whole pipeline testable on Note5 with no GPU
```

### Structure Rationale

- **`kernels/` separated from `pipeline/` and `core/`:** GTM scripts mix DB access and compute. The extraction work (Phases 1-2) must split them. Kernels are pure and location-agnostic, so the same code runs in-process on a GPU machine or inside the worker on DCS4, and tests use fakes. This is the single most important structural decision for the remote-GPU requirement.
- **`gpu/protocol.py` shared by client and worker:** one definition of the bundle format and `job_key`; both sides assert protocol and `stage_version` match, so a stale worker can never silently produce results Note5 will trust.
- **`corpora/*.yaml` vs machine config:** corpus yaml (committed) names sources, schema, tiers, noise rules, model policy (large-v3, language auto-detect), and relative layout. Machine config (never committed) names roots, secrets dir, ffmpeg path, GPU spool path. This is what makes "no hardcoded machine or corpus paths" enforceable.
- **Extras instead of two packages:** a monorepo package keeps the protocol in lockstep; Note5 never installs torch.

## Architectural Patterns

### Pattern 1: Pure compute kernels behind an Executor interface

**What:** A stage that needs a GPU is split into (a) `plan` (Note5: build the job spec from DB state), (b) `kernel` (pure function, runs wherever), (c) `ingest` (Note5: register outputs in one transaction). The orchestrator calls an `Executor`; `LocalExecutor` runs the kernel in-process, `RemoteSpoolExecutor` ships it.
**When to use:** Every stage whose compute location may differ across machines (all GPU stages). Run CPU stages (download, audio, frames) through `LocalExecutor` with the same interface so the runner has one code path.
**Trade-offs:** Slight ceremony (three functions per stage) in exchange for: GPU location is a config value (`gpu.mode: remote|local|off`), moving KAS to DCS4 later is a config change, and the pipeline is fully testable with fake kernels.

**Example:**
```python
class Stage(Protocol):
    name: str
    version: str                      # bump -> ledger rows become stale -> rerun
    requires: tuple[str, ...]
    executor: Literal["local", "gpu"]
    def select(self, ctx: CorpusContext) -> Iterable[WorkUnit]: ...      # ledger query
    def plan(self, ctx, unit: WorkUnit) -> JobSpec: ...                  # inputs (blob shas) + params
    def ingest(self, ctx, unit: WorkUnit, outputs: Outputs) -> None: ... # ONE txn; idempotent

def run_stage(stage, ctx, executor):
    for unit in stage.select(ctx):
        spec = stage.plan(ctx, unit)
        handle = executor.submit(spec)            # idempotent on spec.job_key
        ctx.ledger.mark_submitted(unit, stage, handle.job_key)
    for done in executor.collect():               # non-blocking; may return nothing
        stage.ingest(ctx, done.unit, done.outputs)  # ledger -> done in same txn
```

### Pattern 2: Ledger-driven, resumable, idempotent stages (runs + cursors + stage ledger)

**What:** Three tracking structures with distinct jobs. Do not collapse them.

| Structure | Grain | Answers | Written when |
|-----------|-------|---------|--------------|
| `runs` | one process invocation | "who is working, is it alive, what happened" (pid, host, stage, args, heartbeat_at, status, stats) | start, every N seconds, end |
| `cursors` | per (source_system, stream) | "where does incremental discovery resume" | **in the same transaction** as the records it covers; never before commit |
| `stage_ledger` | per (work unit, stage), `UNIQUE(unit_id, stage)` | "is this unit's stage done, current, failed, or in flight" (`stage_version`, `input_fingerprint`, `status`, `job_key`, `attempts`, `last_error`) | submit, ingest, failure |

Rules that make reruns safe:
1. A stage is *done* iff ledger row is `done` AND `stage_version` equals current AND `input_fingerprint` (hash of input blob SHAs + params) matches. Changing a label prompt, schema or model bumps the version and selectively invalidates only that stage.
2. Outputs are content-addressed (repo SHA-256) and written `.tmp` -> `os.replace`. A crash between writing a file and committing the DB row leaves an orphan blob that the next run re-derives to the same hash (no duplicate); `kas verify` lists orphans.
3. Completion markers are written last (`index.json` for frames, `RESULT.json` for GPU jobs). A directory without its marker is incomplete by definition.
4. Natural keys: `items UNIQUE(source_system_id, external_id)`, `blobs PRIMARY KEY(sha256)`, `labels UNIQUE(item_id, schema, schema_version)`. Ingest uses upsert/`INSERT OR IGNORE`, so replaying a result is harmless.
5. Mutual exclusion: an OS-level file lock per (corpus, stage) under `<corpus>/.locks/` (released automatically when the process dies, unlike PID files) plus the `runs` row with a heartbeat TTL for observability and takeover. A new run that finds a `running` row with a stale heartbeat and a free lock marks it `abandoned` and proceeds.
6. Failure handling: bounded `attempts`, exponential backoff via `next_attempt_at`, permanent-failure state surfaced by `kas status`, never silently retried forever. 401 from a connector is a clean stop with a distinct exit code, not a failure of the unit.

**Trade-offs:** More tables than GTM's minimal runs/cursor, but this is what delivers "reruns never duplicate or lose work" and per-stage re-labeling without re-transcribing.

### Pattern 3: Content-addressed spool for remote GPU jobs (job bundle protocol)

**What:** Note5 never streams data to a running process on DCS4 and DCS4 never reaches back. They exchange files through a **spool directory hosted on DCS4**, which Note5 reaches as an ordinary path (SMB share, e.g. `\\DCS4\kas-spool`), and which the worker sees as a local directory (`D:\KAS-GPU\spool`). Same config key, different per-machine value.

```
spool/
├── cas/<sha[:2]>/<sha>          # input blobs pushed by Note5; skip upload if present; LRU-purged by worker
├── jobs/<job_key>/
│   ├── request.json             # published LAST via request.json.tmp -> rename: appearance == submission
│   ├── state.json               # worker-owned: claimed | running (pid, heartbeat) | failed (error)
│   └── attempt-N.log
├── results/<job_key>/
│   ├── out/...                  # outputs (transcript.json, diar.json, embeddings.f32 + ids.jsonl, labels.jsonl)
│   └── RESULT.json              # written LAST: {status, output sha256s, kernel+model versions, timings}
├── ack/<job_key>                # written by Note5 after successful ingest; worker may purge results after N days
└── control/PAUSE                # flag file: worker stops claiming (also honoured for GTM coordination)
```

`request.json` (no secrets, ever):
```json
{
  "protocol": 1,
  "job_key": "sha256 of canonical {stage, stage_version, params, sorted input shas}",
  "corpus": "learning",
  "stage": "transcribe",
  "stage_version": "asr-1.0+large-v3",
  "params": {"model": "large-v3", "compute_type": "int8_float16", "language": "auto", "vad": true, "word_timestamps": true},
  "inputs": [{"sha256": "...", "role": "audio", "bytes": 14000000}],
  "priority": 50
}
```

Key properties:
- **Idempotency is the directory name.** `job_key` is a hash of (stage, stage_version, params, input SHAs). Resubmitting an identical job finds `jobs/<key>/` and returns the existing handle: still queued -> wait; done -> just collect; failed -> client bumps `attempt` explicitly. Two corpora sending the same audio blob share the CAS input and (if the same corpus-independent params) the same result.
- **Pull, not push, for results.** Note5 is a laptop that sleeps; it initiates every connection. `kas gpu collect` (also run at the start of every `kas run`) copies `results/<key>/out` into `<corpus>/raw/gpu/<key>/`, verifies each file's SHA-256 against `RESULT.json`, then runs the stage's `ingest` in one DB transaction, then writes `ack/<key>`. Treat GPU output exactly like a connector's staged raw: stage -> records.
- **Batches, not per-item jobs, for small units.** Transcribe/diarize: one job per media file (inputs are large-ish, outputs small). Label/embed: one job per batch of N units (`inputs.jsonl`), results as `labels.jsonl` / `embeddings` keyed by unit id; the worker appends incrementally, so a half-finished job still yields ingestible partial results and a rerun resumes from the missing unit ids.
- **Serialization is a property of the single worker,** not of a distributed lock: one process, one loop, one heavy job at a time. Priority + FIFO inside the loop. Phase 5's "two corpora submit, one at a time" is then satisfied by construction because the worker is corpus-agnostic (it never opens any DB).
- **Worker self-healing:** on start, any `state.json` in `running` with a stale heartbeat is moved back to queued (kernels write outputs to `.tmp` then rename, so rerun is safe). Heartbeat file touched every few seconds during long ASR.
- **GPU guard:** before claiming, check `control/PAUSE`, free VRAM and foreign GPU processes (`nvidia-smi`) because DCS4 also runs GTM's live transcribe/describe jobs which KAS does not control. If the GPU is busy with non-KAS work, wait; do not contend (GTM measured 0.81x for sharing on long jobs).
- **Provenance:** `RESULT.json` records kernel package version, model name/revision and params; Note5 stores them on the derived rows so every transcript/fact can say which model produced it.
- **Transport abstraction, v1 = plain paths.** `SpoolTransport` with a single implementation over `pathlib` (UNC path or mapped drive). The protocol is just files, so an SFTP/SSH or HTTP transport can be swapped in later without touching stages. Do not build an HTTP job server (FastAPI + auth + state) for v1; it is more code than the problem needs.

**Trade-offs:** The share and a resident worker must be set up once on DCS4 (Scheduled Task at logon, restart on failure). In exchange there is no remote-exec path, no inbound port on Note5, no broker (Redis/RabbitMQ/Celery are overkill for one worker and a few thousand jobs), and the whole system is debuggable by looking at folders. Cost of data movement is small: **only audio goes out** (Opus about 14 MB/hour, so 30 h of course audio is about 420 MB; the 40-50 GB of video never leaves Note5), label/embed inputs are text (a few MB), results are JSON or small float arrays.

### Pattern 4: Config layering as "what / where / secret" with provenance

**What:** Three separate sources, each with one job.
- `corpora/<name>.yaml` (in repo): what the corpus is. Sources, label schema, tiers, noise rules, model policy, relative layout. Contains no machine paths.
- `~/.kas/config.yaml` (per machine): where things are and which tools exist. `corpus_root`, per-corpus root overrides, `secrets_dir`, `tools.ffmpeg`, `gpu.mode`, `gpu.spool`, `gpu.query_embed_url`.
- `<secrets_dir>\.env.<system>` (per machine, outside repo and corpora): credentials only.

Resolution for each scalar: CLI flag > env var (`KAS_*`) > machine config > built-in default (`C:\KAS`, `~/.kas/secrets`), with per-corpus override `corpora.<name>.root` in machine config taking precedence over the global `corpus_root` for that corpus. The resolver returns a frozen `CorpusContext` that records where each value came from; `kas config show` prints values with provenance (secrets redacted, only the expected path named); `kas doctor` validates them.

```yaml
# ~/.kas/config.yaml on Note5
corpus_root: C:\KAS
secrets_dir: ~/.kas/secrets
corpora:
  learning: { root: D:\KAS-big }          # per-corpus override (e.g. video-heavy corpus on another drive)
tools: { ffmpeg: C:\tools\ffmpeg\bin\ffmpeg.exe }
gpu:
  mode: remote                            # remote | local | off
  spool: \\DCS4\kas-spool
  query_embed_url: http://dcs4:11434      # synchronous, low-latency query embedding only (see Data Flow)
---
# ~/.kas/config.yaml on DCS4 (worker host)
gpu: { mode: local, spool: D:\KAS-GPU\spool }
```

Design rules that make this hold up:
- Paths stored in the DB are **relative to the corpus root** (blob paths are derived from the SHA, never stored), so a corpus can be moved to another drive or machine by copying the folder and changing config.
- Only the context object builds paths; a lint/test greps for `C:\\`, `os.environ`, and `Path.home()` outside `config/`.
- `kas doctor` refuses a corpus root on a network/remote drive (check `GetDriveType`; SQLite single-writer rule), checks free space (preflight before bulk download), secrets file presence (names the expected path, never prompts), spool reachability, ffmpeg, and worker heartbeat.
- A missing secrets file is a typed error naming the path; secrets never enter job requests, logs, or exceptions (redaction filter on the logging root).

### Pattern 5: Connector contract = stage raw first, parse second

**What:** `Connector.discover(cursor) -> Iterator[RawPage]` writes each API response to `raw/<system>/...` atomically before anything is parsed; `parse(raw) -> Records` is a pure function; `fetch_files(record)` downloads to `.part`, verifies size against platform metadata, hashes, and moves into the repo. Re-parsing from `raw/` never calls the network. The HTTP client given to connectors only exposes GET/HEAD and a rate limiter (1-2 concurrent, pauses); 401 raises `SessionExpired`, which the runner treats as a clean stop that preserves the cursor.
**When to use:** Always, including the Curseduca connector. Staging raw is what lets parsers be fixed and re-run without re-hitting a rate-limited platform.
**Trade-offs:** Extra disk for raw JSON (tiny for Curseduca). For session auth, the simplest robust design is that the connector reads the bearer token and api key from `<secrets_dir>\.env.curseduca` (refreshed out-of-band from the browser session) rather than driving the browser from inside KAS; this needs a phase-level spike (see Open Questions).

### Pattern 6: Provenance as a first-class data model (citation is the core value)

**What:** Everything derived carries a locator back to its source, so `cite` is a join, not a reconstruction.
- `items`: `(id, source_system_id, external_id, kind, parent_item_id, title, blob_sha, duration_s, ...)`; companions (audio, frames, transcript, lesson_md) are items linked to a parent.
- `segments`: transcript segments with `t_start, t_end, speaker?` (text in `content` for FTS5 keyed by segment or by item, whichever the chunker needs).
- `chunks`: `(item_id, ordinal, text, char_start, char_end, t_start, t_end)`. The chunker (1500/200) must carry a time map so every chunk resolves to an `@mm:ss` range.
- `labels`: `(item_id, schema, schema_version, model, prompt_hash, json)`; `facts`: one row per extracted fact `(label_id, text, src_item_id, t, frame_ref?)`.
- **Fact verification is deterministic, not LLM-trusted:** at ingest, check `src_item_id` exists, `t` is within the media duration, `frame_ref` resolves in the frame `index.json`, and (where the schema supplies a quote) the quote fuzzy-matches the transcript near `t`. Facts failing verification are stored flagged, not served by `facts`/`cite` by default.
- `lesson.md` is a derived view (pure function of transcript + frame index), registered as a companion item with `indexed=0` so it does not double-count in FTS; `kas lesson` can regenerate it.

### Pattern 7: Search without extra infrastructure

**What:** FTS5 for lexical, float32 embedding BLOBs in a `chunk_embeddings(chunk_id, model, dim, vec)` table for semantic, brute-force cosine in numpy, fused with reciprocal rank fusion. At learning scale (about 30 h audio, order of a couple of million characters, on the order of 1-2K chunks of 1024-d bge-m3 vectors, around 4-8 MB) a full scan takes milliseconds.
**When to use:** v1 and any corpus up to roughly 100-200K chunks. Add `sqlite-vec` or an ANN index only past that. `sqlite-vec` is still pre-v1 with possible breaking changes, and SQLite's own `vec1` extension is new (announced March 2026) and still incomplete; neither is worth a native-extension-loading dependency on Windows for v1.
**Trade-offs:** None at this scale; keep `model` and `dim` columns so a model change re-embeds cleanly through the ledger (new `stage_version`).

## Data Flow

### Pipeline Flow (per work unit, e.g. one lesson)

```
Curseduca API ──(Note5, throttled, GET only)──► raw/curseduca/*.json         [stage raw]
        │ parse (pure)                                                         
        ▼                                                                      
items + source rows, cursor advanced in same txn                               [records]
        │ fetch_files (.part, size check, sha256)                              
        ▼                                                                      
repo/ blob: video (stays on Note5)                                             [files -> repo]
        │ ffmpeg (CPU, Note5)                                                  
        ├──► audio.opus (blob)      ├──► frames/ + index.json (marker last)    [media CPU]
        │
        │ plan: inputs = {audio sha}                                           
        ▼                                                                      
 GPU job: transcribe ──spool──► DCS4 worker ──spool──► results ──► ingest      [GPU stage 1]
        │ (immersions only) diarize job, same path                             
        ▼                                                                      
 segments + content(FTS5) + lesson_md (derived)                                [register]
        │ label plan: sectioned transcript + schema + model                    
        ▼                                                                      
 GPU job: label ──spool──► labels.jsonl ──► ingest + fact verification         [GPU stage 2]
        │ chunk (1500/200 + time map)                                          
        ▼                                                                      
 GPU job: embed ──spool──► vectors ──► chunk_embeddings                        [GPU stage 3]
        ▼                                                                      
 kas verify: DB <-> files <-> source counts (registry counts == courses page)  [report/verify]
```

Local stages on Note5 and remote stages on DCS4 overlap: while DCS4 transcribes lessons 1..N, Note5 downloads N+1... The runner is therefore **submit/collect (async)**, not call/return: `kas run` loops {collect finished jobs -> ingest, submit newly eligible units, advance local stages} and exits when nothing is in flight or it is paused. Because state is in the ledger and spool, killing and restarting it at any point loses nothing.

### Read Flow

```
Claude session (CIM) ─► MCP tool (search | cite | facts | lesson) ─┐
Terminal user ──────────► kas CLI (same services)                  ├─► services ─► read-only SQLite connection (Note5, local)
                                                                   │          └─► blob repo (frames, lesson.md)
 query embedding (semantic leg) ──► synchronous HTTP to DCS4 Ollama bge-m3 (NOT via spool) ─► fallback: FTS-only + warning
```

Query-time embedding must be interactive, which a file-spool queue is not. Use a direct synchronous call to the embedding endpoint on DCS4 (small, sub-second, not a "heavy job" in the GTM sense) or an optional CPU ONNX bge-m3 on Note5; if neither is reachable, degrade to BM25 and say so in the response. Corpus embeddings are still produced through the spool queue so the one-heavy-job rule holds for bulk work.

### State Management

```
 kas.db (single writer = the orchestrating process on the owner machine)
   items / blobs / content / segments / chunks / labels / facts / chunk_embeddings   (data)
   runs / cursors / stage_ledger / gpu_jobs                                           (control)
 spool (on DCS4) = transport + cache only; always reconstructible; never source of truth
 raw/ + repo/    = source of truth for everything that can be re-derived (parse, register, label)
```

All writes go through a small number of short transactions in the orchestrator (WAL, `busy_timeout`, `foreign_keys=ON`). The MCP server and CLI readers open the DB `mode=ro`/`query_only` so they can run during a long ingest.

### Key Data Flows

1. **Stage raw -> records:** every external response lands in `raw/` before parsing; cursor commits with the records it covers.
2. **GPU round trip:** inputs by SHA into `cas/`, request published last, result published last, pulled and verified by Note5, ingested in one transaction, then acked. The DB is never on the wire.
3. **Re-derivation:** change a schema/prompt/model -> bump `stage_version` -> ledger marks only the dependent stage stale -> new jobs -> new `labels` rows (old version retained or superseded per policy); transcripts and downloads untouched.
4. **Verification:** `kas verify` cross-checks `blobs` rows vs files vs re-hash sample, orphan blobs, ledger vs outputs, and registry counts vs source counts (the Phase 6 exit criterion).

## Component Boundaries

| Component | Owns | Talks to | Must NOT |
|-----------|------|----------|----------|
| access (CLI/MCP) | read services, tool schemas | core.db (read-only), repo (read), embed endpoint | write DB, call connectors, run kernels |
| pipeline runner | selection, locks, run loop | ledger, executors, stages | contain source- or model-specific logic |
| connectors | raw staging, parsing, file fetch | network (GET/HEAD), core.repo, core.registry | write to sources, read secrets other than its own `.env.<system>`, touch GPU |
| media (CPU) | ffmpeg derivations, renderers | core.repo, registry | do ASR/diarization |
| kernels | compute | files in, files out | import `core`, open any DB, read machine config, hold state |
| gpu.client | bundle build, spool I/O, `gpu_jobs` mirror | spool path, ledger | block on a job; assume the worker is up |
| gpu.worker | claim/run/heartbeat, GPU guard | spool dir (local), kernels | read corpus DB/repo, receive secrets, call back to Note5 |
| label engine | prompt assembly, validation, fact checks | executors, registry, schemas | embed model names or prompts in code (they live in `schemas/*.yaml`) |
| core | schema, repo, ledger, registry | filesystem on the owner machine | import from connectors/media/label (dependency points inward only) |

Dependency direction: `access` and `pipeline` depend on `core`; `connectors`, `media`, `label`, `search` depend on `core` and `pipeline`; `kernels` and `gpu.protocol` depend on nothing in KAS. `gpu.worker` depends on `kernels` + `gpu.protocol` only.

## Suggested Build Order

Dependency-driven. Items on the same line can proceed in parallel.

1. **Config + context + `doctor`** (no dependencies). Everything else takes a `CorpusContext`. Includes corpus yaml loader and the "remote drive" guard.
2. **Core:** migrations, db, repo (put/get/verify), registry, runs + cursors + stage ledger, file locks. Needs 1.
3. **Stage framework + LocalExecutor + fake kernels/fake spool test harness.** Needs 2. This makes all later work testable on Note5.
4. **Kernel extraction from GTM (strip DB access) AND the minimal GPU spool: `gpu.protocol` + `RemoteSpoolExecutor` + `gpu.worker`, `transcribe` only.** Needs 3. **Seed plan correction:** the plan puts the GPU queue in Phase 5, but Note5 has no GPU, so Phase 2's "local MP4 -> transcript" and Phase 3's "Module 01 end to end" cannot pass without remote dispatch. Build the single-job spool path now; Phase 5 becomes hardening (priorities, multi-corpus, GPU guard against GTM runs, purge/ack, `kas gpu status`).
5. **Media CPU stages:** ffprobe, Opus audio, keyframes + `index.json`, register transcript/companions/FTS, `lesson.md` renderer. Needs 2-3; the transcript path needs 4.
   In parallel with 4-5: **Curseduca connector** (discover, raw staging, watch/video metadata, resumable download with size check and free-space preflight, 401 clean stop). Needs 2-3 only, no GPU.
6. **Diarize job** (immersions): same spool path, new kernel. Needs 4.
7. **Label engine + `course-auction` schema + fact verifier.** Needs 4 (label kernel runs via spool) and registered transcripts from 5. Start with a handful of lessons to iterate on the schema before scaling.
8. **Chunker + embeddings + hybrid search.** Needs 5 (segments with timestamps) and 4 (embed job). Includes the synchronous query-embedding endpoint decision.
9. **Access: CLI `search/cite/facts/lesson` and MCP server.** Needs 7-8 (CLI `search` over FTS can ship as soon as 5 lands for early dogfooding).
10. **Scale-up and hardening:** GPU worker hardening (Phase 5 scope), full-course run with disk preflight, throttling, `verify` against the courses page counts.
11. **Later milestones:** `infonova` migration (adds second corpus, sharing a worker already proven multi-tenant), APEX; `messages` table and mail/ERP connectors are added then, not in v1 (generalize only when a second corpus needs it).

## Scaling Considerations

KAS scales by corpus size, not users.

| Scale | Architecture Adjustments |
|-------|--------------------------|
| `learning` v1 (~150 lessons + immersions + bonus; ~30-60 h audio; 40-50+ GB video) | Everything above as-is. Bottlenecks are download pace (1-2 concurrent, platform-throttled) and Note5 disk (85 GB free), not GPU: ASR at ~64x is about 30 GPU-minutes for the main course. Brute-force vectors and FTS5 are instant. |
| Mid corpus (10K-100K items, mail/ERP) | FTS5 still fine; keep transcripts/long docs as external-content FTS to avoid duplication; label throughput (LLM on 4090) becomes the long pole, so rely on SHA dedup before labeling (GTM saved ~64%), batch jobs, partial-result ingestion. Repo directory fan-out of 2 levels. |
| GTM-scale (`infonova`, 1M+ chunks) | Move vectors to an ANN index (sqlite-vec once stable, or hnswlib sidecar rebuilt from `chunk_embeddings`); periodic WAL checkpoint and `ANALYZE`; consider hosting that corpus on DCS4 with KAS running there (`gpu.mode: local`), exposing reads via MCP/CLI. The Executor and config design already support this move. |

### Scaling Priorities

1. **First bottleneck:** disk and download pace on Note5 for video. Mitigate with free-space preflight before each bulk download, per-corpus root override (or a repo-root override) to a larger drive, resumable `.part` downloads, and processing lessons as a pipeline (download -> extract audio -> submit) rather than download-everything-first.
2. **Second bottleneck:** DCS4 GPU contention with GTM's live runs. Mitigate with the worker's GPU guard and PAUSE flag; never run KAS jobs concurrently with a foreign heavy job.

## Anti-Patterns

### Anti-Pattern 1: SQLite (or the blob repo's index) on a network share, or written from DCS4

**What people do:** Put `kas.db` on a shared folder so both machines "just work", or have the GPU box update rows directly.
**Why it's wrong:** SQLite documents network filesystems as unsupported-at-your-risk (broken locking, out-of-order writes, corruption); WAL needs same-host shared memory.
**Do this instead:** Single-writer rule; job bundles over the spool; ingest on the owner machine. Make `kas doctor` refuse a remote-drive corpus root.

### Anti-Pattern 2: Shipping video (or whole corpora) to the GPU machine

**What people do:** Mirror the corpus to DCS4 so the worker "has everything".
**Why it's wrong:** 40-50 GB of video to transcribe 400 MB of audio; creates a second copy to keep consistent and a privacy surface for company-vs-personal separation.
**Do this instead:** Extract audio/text on Note5; push only the minimal content-addressed inputs; purge the DCS4 cache by LRU/ack.

### Anti-Pattern 3: A broker or workflow framework for one worker

**What people do:** Stand up Celery + Redis, Airflow, Prefect, or a FastAPI job server.
**Why it's wrong:** Extra services to run and secure on two Windows machines for one serial GPU worker; Windows support is weak for several of them; state ends up outside the ledger and diverges from it.
**Do this instead:** File spool + resident worker + ledger table. Keep the bundle format transport-independent so a transport swap is possible later.

### Anti-Pattern 4: Kernels that know about the DB or config

**What people do:** Port GTM `transcribe.py` as-is (reads the DB queue, writes rows directly).
**Why it's wrong:** It cannot run on DCS4 without the DB, blocks remote execution, and cannot be tested without a GPU.
**Do this instead:** Extract compute into pure functions; move DB reads/writes to `plan`/`ingest` on the owner machine. Treat this as explicit extraction work in Phases 1-2, not an afterthought.

### Anti-Pattern 5: Advancing a cursor, or marking a ledger row done, before the data is committed

**What people do:** Update the cursor after fetching a page, or flag "done" when a job is submitted.
**Why it's wrong:** A crash loses a page or a result permanently and silently, violating "never lose work".
**Do this instead:** Cursor and ledger transitions in the same transaction as the records they describe; `done` only after ingest; completion markers last.

### Anti-Pattern 6: Absolute paths and machine facts in the DB, corpus yaml, or job requests

**What people do:** Store `C:\KAS\learning\repo\...` in rows, or put UNC paths in `request.json`.
**Why it's wrong:** The corpus cannot move across drives/machines; breaks the portability constraint and the per-corpus root override.
**Do this instead:** Store SHA-256 and corpus-relative paths only; resolve at runtime through the context object.

### Anti-Pattern 7: One mega-job per stage ("transcribe the whole course")

**What people do:** Submit everything as a single job for simplicity.
**Why it's wrong:** No partial progress, an all-or-nothing retry, and the GPU is blocked for other corpora.
**Do this instead:** Per-media-file jobs for ASR/diarize and bounded batches (N units) for label/embed, with incremental result files.

### Anti-Pattern 8: Trusting model-produced citations

**What people do:** Store `{text, src, t}` exactly as the LLM emitted it.
**Why it's wrong:** The core value is exact citability; hallucinated timestamps or lesson ids break it silently.
**Do this instead:** Deterministic fact verification at ingest (item exists, `t` within duration, frame resolves, quote near `t`); flag and hide failures.

### Anti-Pattern 9: Indexing both the transcript and the derived `lesson.md`

**What people do:** Register every companion as searchable content.
**Why it's wrong:** Duplicate hits, skewed BM25, double embeddings.
**Do this instead:** Derived views are items with `indexed=0`; only the transcript segments are searchable.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Curseduca (portal, `clas.curseduca.pro` BFF, `player.curseduca.pro`) | Read-only connector, token + api key from `.env.curseduca`, raw staged, HLS/MP4 download with size check | 401 = clean stop; 1-2 concurrent with pauses; only items on the user's courses page; never log tokens. Token refresh from the browser session is a manual/out-of-band step in v1. |
| DCS4 spool (SMB share, hosted on DCS4) | Plain filesystem ops through `SpoolTransport` | SMB directory caching can delay visibility of new files by seconds: poll with tolerance, rely on marker-last, never on directory-listing timing. Rename is atomic within one share. Credentials live in Windows credential store, not KAS secrets. Note5 asleep/offline = `gpu.client` fails fast with "spool unreachable" and units stay `pending`. |
| DCS4 embedding/LLM endpoint (Ollama, bge-m3, qwen3) | (a) invoked by the worker locally for queued jobs; (b) direct HTTP from Note5 for query-time embedding only | Bulk work must go through the queue. Expose the port only on the LAN. |
| Anthropic Haiku Batch (GTM's paid label path) | Provider behind the label engine, run from Note5 (needs no GPU) | Gated by preflight against current docs, cost estimate, cap and user approval; request bodies still contain no secrets beyond the API key read from the secrets dir. Not part of the GPU queue. |
| ffmpeg / ffprobe | Subprocess on Note5 | Path from machine config. |
| MCP clients (Claude Code sessions, CIM) | MCP Python SDK, stdio transport, read-only tools | `pip install mcp` currently installs the 1.x line (`FastMCP`); a 2.x line renames the server class (`MCPServer`). Pin the version. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| pipeline runner <-> stages | `Stage` protocol (select/plan/ingest) | Only place source-specific logic enters the runner. |
| stages <-> executors | `JobSpec` in, `Outputs` out, `job_key` handle | LocalExecutor and RemoteSpoolExecutor are interchangeable. |
| gpu.client <-> gpu.worker | Files in the spool, `protocol.py` schema + version check | The only cross-machine boundary for writes. Versions mismatch = worker refuses the job with a clear error in `state.json`. |
| access <-> core | Read-only SQLite connection + repo reads | The access layer is also the only future place to add network exposure (MCP over HTTP from the owner machine), keeping SQLite local. |
| connectors <-> core | `registry` DAOs, `repo.put`, raw staging helpers | Connectors never write SQL directly. |
| label engine <-> schemas | YAML (prompt, JSON schema, routing, model) loaded by name from the corpus yaml | Schema version feeds `stage_version` and `prompt_hash`. |

## Open Questions (for phase-level research)

- **Python environment split.** Note5 runs Python 3.13. Wheel availability for `ctranslate2`/faster-whisper, `torch` and `pyannote` on 3.13 was not verified; the DCS4 worker may need its own venv on a different interpreter. The shared `gpu.protocol` must therefore stay pure-Python and dependency-light, and the worker venv is deployed separately (`pip install kas[gpu]`) with version pinned in `RESULT.json`. Verify in the kernel-extraction phase.
- **SMB behaviour spike.** Confirm on the real Note5 <-> DCS4 link: atomic rename, large-file copy throughput, directory cache delay, behaviour on Note5 sleep/wake, credentials persistence. If the share is not workable (policy, firewall), fall back to an SFTP transport (Windows OpenSSH server) behind the same `SpoolTransport` interface.
- **Session-token acquisition for Curseduca** (manual paste into `.env.curseduca` versus automated extraction from the browser) and token lifetime across a multi-day crawl.
- **Query-time embedding path** (DCS4 Ollama over HTTP vs CPU ONNX on Note5 vs FTS-only) and what the MCP tool returns when degraded.
- **Whether videos live in the content-addressed repo** (recommended: yes, for dedup/verify, with the repo root overridable per corpus for disk relief) or in a separate `media/` path.
- **Label execution for long immersion transcripts:** sectioning/map-reduce strategy and context window of the chosen local model; may need a quality spike before the Phase 4 schema is frozen.
- **Laptop power behaviour for long detached runs:** `kas run --detach` plus sleep/lid policy; resumability tolerates interruption, but unattended throughput needs power settings or a move to DCS4.

## Sources

- SQLite, "SQLite Over a Network, Caveats and Considerations" (https://www.sqlite.org/useovernet.html) — HIGH; network-filesystem risk, single-host WAL, proxy/client-server alternatives.
- SQLite, "Write-Ahead Logging" (https://www.sqlite.org/wal.html) — HIGH (WAL requires shared memory, same-host connections; from prior knowledge, consistent with the page above).
- sqlite-vec project (https://github.com/asg017/sqlite-vec) and SQLite `vec1` docs (https://sqlite.org/vec1/doc/trunk/doc/vec1.md) — MEDIUM; both pre-maturity as of this research, basis for brute-force-first recommendation.
- MCP Python SDK on PyPI (https://pypi.org/project/mcp/) — MEDIUM; sources disagree on which major line is "current stable", plain install gives 1.x, 2.x renames `FastMCP` to `MCPServer`.
- `C:/Projects/KAS-Knowledge-Assimilation/PLAN.md` (sections 2-3, 5-6) and `.planning/PROJECT.md` — HIGH for requirements and GTM-proven conventions (8-stage standard, atomic writes, heartbeat/cursor, one heavy GPU job at a time, large-v3 + language auto-detect, SHA dedup).
- Spool/job-bundle protocol, ledger, kernel/executor split, config layering, and scale estimates are original design from standard patterns (content-addressed stores, claim-by-rename spool directories, transactional outbox/ledger, hexagonal ports and adapters) — MEDIUM; validate with the SMB spike above.

---
*Architecture research for: local-first knowledge assimilation engine with remote GPU execution*
*Researched: 2026-11-28*
