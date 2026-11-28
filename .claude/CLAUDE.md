<!-- GSD:project-start source:PROJECT.md -->

## Project

**KAS — Knowledge Assimilation**

One generic engine that turns any source (file stores, mailboxes, ERPs, ad platforms, course platforms, recordings) into a searchable, labeled, citable corpus. Sources plug in through connectors, labels come from schemas declared as data, and GPU-heavy work runs on remote GPU workers on any host set in machine config. Every project (e.g. GTM, CIM, APEX) consumes a corpus through CLI/MCP instead of building its own ingestion. Built for the user's own projects. Nothing source-, schema- or machine-specific is hardcoded; the first instances are examples: the Smart Academy course (via the Curseduca connector, labeled with the `course-auction` schema) becomes the `learning` corpus feeding CIM, with GPU work on DCS4. Delivery is fast-first: v1 starts on DCS4 with GTM's working tooling copied into KAS, and generalization comes incrementally.

**Core Value:** Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.

### Constraints

- **Disk:** Videos are kept (~40–50 GB+) — preflight free space on the corpus volume before each bulk download; per-corpus root override allows another drive
- **GPU:** Client machines may have no GPU (Note5 has none) — ASR/diarization/labeling/embedding go to the configured GPU host (first: DCS4); one heavy GPU job at a time
- **Privacy:** One DB + one repo per corpus; company and personal data never mix
- **Secrets:** Only in the per-machine secrets dir, outside every repo and corpus folder; never printed, logged or committed; missing file = clear error, never a prompt
- **Source safety:** Connectors read-only; no deletes or moves of source data except what a plan names
- **Platform pace:** 1–2 concurrent requests with pauses; stop cleanly on 401; personal offline use only
- **Ops:** Atomic writes (`.tmp` → replace), lock files, long runs (> ~10 min) detached with logs under the corpus folder; idempotent and resumable
- **Paid jobs:** Preflight against current docs, estimate, cap, user approval
- **Language:** English for code, docs, commits, identifiers; Portuguese only inside label prompts/content
- **Portability:** No hardcoded machine, host or corpus paths; everything via corpus config + machine config

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

- **Details in `.planning/research/STACK-DETAILS.md`** (alternatives, what NOT to use, stack patterns, version compatibility, sources, gaps/spikes). Planners and researchers: read it before planning any phase that touches the stack. Kept out of this file because GSD embeds this file into .claude/CLAUDE.md, loaded every session.

## Headline Decisions

## Recommended Stack

### Core Technologies

| Technology | Version (verified 2026-11-28) | Purpose | Why Recommended | Confidence |
|------------|-------------------------------|---------|-----------------|------------|
| Python | 3.13.x (Note5 has 3.13.14); `requires-python = ">=3.12"` | Runtime | numpy 2.5.5 requires >=3.12, pyannote 4.1 requires >=3.11, mcp 2.x pulls modern anyio/starlette. Use the same minor version on DCS4 (3.12 or 3.13) to keep `uv.lock` valid on both. | HIGH |
| uv | 0.13.x (not installed on Note5 yet: `winget install astral-sh.uv`) | Env, lockfile, `uv tool install`, PyTorch index routing | One lockfile for both machines; first-class CUDA index routing via extras (documented by Astral); `uv tool install .` gives a global `kas` command per machine. | HIGH |
| hatchling | 1.33.x | Build backend | Minimal, src layout, no setup.py. Entry point `kas = "kas.cli:app"`. | HIGH |
| SQLite (stdlib `sqlite3`) | 3.50.4 bundled in Python 3.13.14 on Note5; FTS5 verified available; `enable_load_extension` present | Corpus DB (items, content FTS5, embed, runs, registry) | Already proven in GTM. One DB per corpus. WAL mode + `busy_timeout` so the MCP server reads while ingestion writes. Never place the DB on a network share. | HIGH |
| Typer | 0.29.3 (`>=0.29,<0.30`; releases are weekly, still 0.x, pin via lockfile) | CLI (`kas corpus|ingest|media|gpu|label|search|mcp ...`) | Type-hint-driven, Click underneath (mature, Windows-safe), subcommand groups map 1:1 to the `core/ media/ label/ gpu/ access/` layout. `envvar=` support documents env names in `--help`. | HIGH (version) / MEDIUM (choice) |
| pydantic | 2.14.4 | Models: corpus YAML, label schemas, job payloads, MCP tool I/O | Single validation layer; `model_json_schema()` feeds Ollama structured outputs directly (documented pattern) and MCP output schemas. | HIGH |
| pydantic-settings | 2.16.3 (`pydantic-settings[yaml]`) | Machine config layering | Source order init-kwargs > env > YAML file > defaults is a small `settings_customise_sources` override; supports `env_prefix="KAS_"` and nested overrides (`KAS_CORPORA__LEARNING__ROOT`). Typer passes only the flags the user actually gave. | MEDIUM (YAML extra confirmed in package metadata; override pattern from docs/training memory) |
| mcp (official MCP Python SDK) | 2.3.0 (requires Python >=3.10; README says 3.11+); `from mcp.server import MCPServer` | MCP server: `search`, `cite`, `facts`, `lesson` | SDK 2.x is "the current stable release line" per official docs; `MCPServer` descends from FastMCP 1.0 and covers tools/resources over stdio + Streamable HTTP. Fewest moving parts for a read-only 4-tool server. Pin `mcp>=2.3,<3`. | HIGH (version) / MEDIUM (API details) |
| httpx2 | 2.16.2 (`import httpx2`) | Connector HTTP (Curseduca), downloads with Range resume, GPU-job client | Pydantic took over stewardship of httpx (httpx 0.29.0 is the last 0.x; 1.0 is only dev builds). `mcp` 2.3.0 already requires `httpx2>=2.10.0`, so one client library, not two. | MEDIUM (verified package + dependency; API parity with httpx assumed, spike on `MockTransport`) |
| ffmpeg / ffprobe | 9.0.2 on Note5 (gyan.dev full build) | Opus audio, keyframes, HLS fallback, duration | Proven GTM recipe. CPU-only work, so it stays on Note5. | HIGH |

### GPU / Media Stack (runs on DCS4 only; install via `kas[gpu]`)

| Technology | Version | Purpose | Why / Constraint | Confidence |
|------------|---------|---------|------------------|------------|
| faster-whisper | 1.2.1 (2025-10-31, no newer release) | ASR large-v3, `int8_float16`, `BatchedInferencePipeline` batch 8, VAD, word timestamps, language auto-detect | Keep GTM decision. Still the standard CTranslate2 Whisper runner; depends on `ctranslate2>=4,<5` and PyAV (`av`), so it does **not** need system ffmpeg. | HIGH |
| ctranslate2 | 4.9.1 (2026-11-22) | Inference engine for faster-whisper | CUDA 12 + cuDNN 9 only (README). Since 4.6.3 Conv1d has a pure-CUDA path so cuDNN is optional for Whisper. 4090 (sm89) is fully supported. Let faster-whisper resolve it; pin through `uv.lock`. | HIGH |
| pyannote.audio | 4.1.1 (2026-11-19; needs Python >=3.11, torch>=2.8, torchcodec>=0.7) | Diarization, pipeline `pyannote/speaker-diarization-community-1` | 4.x dropped sox/soundfile backends: audio I/O is **torchcodec -> system FFmpeg shared DLLs** or **in-memory waveform**. Use in-memory (see Pitfall note below). `use_auth_token` renamed `token`; HF token required, model terms accepted once. | HIGH (changelog read) |
| torch (+torchaudio, torchcodec) | Baseline = **GTM's frozen DCS4 versions**; latest on PyPI is torch 2.15.0 (cu126/cu128/cu130 wheels on download.pytorch.org) | Runtime for pyannote | pyannote 4.0.2 had to pin torch/torchcodec to avoid a segfault; mismatches are the #1 breakage source. Route via `[tool.uv.sources]` with an `explicit` `pytorch-cu128` index and a `gpu` extra. Check `nvidia-smi` driver supports the chosen CUDA tag. | MEDIUM |
| Ollama | v0.40.19 on GitHub (2026-11-26); keep whatever DCS4 runs | Local LLM labeling + embeddings | Structured outputs via `format=<JSON schema>`, temperature 0, also put the schema in the prompt (official tips). | HIGH (docs read) |
| qwen3:14b | 9.3 GB, 40K ctx (Ollama library tag) | Label engine default model | GTM-proven. Model name lives in `label/schemas/*.yaml`, so swapping to a newer generation is a config change. Re-benchmark on Portuguese course content before Phase 6 rather than now. | MEDIUM |
| bge-m3 (Ollama) | 567M params, 1.2 GB, 8K ctx, dense vectors (1024-d) | Embeddings, chunk 1500 / overlap 200 | GTM-proven. Via Ollama you get dense vectors only (no sparse/ColBERT); that is enough with FTS5 supplying the lexical side. Use `/api/embed` with batched `input`. | MEDIUM |

### Remote GPU Job Service (new in KAS; Phase 5, but its contract shapes Phases 2 and 4)

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| FastAPI | 0.165.0 | gpud HTTP API on DCS4 (`PUT /blobs/{sha256}`, `POST /jobs`, `GET /jobs/{id}`, `GET /jobs/{id}/result`, `POST /jobs/{id}/cancel`) | Pydantic-typed payloads reuse KAS job models; already adjacent to the starlette/uvicorn pulled in by `mcp`. | MEDIUM |
| uvicorn | 0.55.0 | ASGI server, bound to DCS4 LAN IP only | Same server already pulled by `mcp`. | HIGH |
| SQLite (DCS4-local file) | stdlib | Durable queue: `jobs(id, kind, idempotency_key UNIQUE, status, lease_expires, ...)` | Atomic claim with `BEGIN IMMEDIATE` + `UPDATE ... RETURNING`; lease/heartbeat to recover a job stuck `running` after a crash or reboot. One worker => no contention. File lives on DCS4's local disk, never shared over SMB. | MEDIUM |
| filelock | 4.3.2 | Cross-platform lock files (single-instance guards, "one heavy GPU job" guard) | Matches existing lock-file convention; works on Windows. | HIGH |
| Windows Scheduled Task (At log on, LogonType Interactive, restart on failure) | OS feature | Process supervisor for gpud on DCS4 | Runs in the user's interactive session, avoiding the Session 0 / WDDM GPU-access problem of services and sshd-spawned processes (see Pitfalls). | MEDIUM |
- Jobs are **content-addressed and idempotent**: `idempotency_key = sha256(kind + input_sha256s + params + model_version)`. Resubmitting returns the existing job or cached result. This is the Core Value (reruns never duplicate or lose work) applied to the network.
- Only **audio (Opus, ~14 MB/h) and text** cross the LAN; video never leaves Note5. Upload is verified by SHA-256 server-side.
- The worker runs each job in a **fresh subprocess** (`python -m kas.gpu.run <job.json>`): frees VRAM between jobs and keeps ctranslate2 and torch DLL loading isolated.
- Ollama on DCS4 stays on `127.0.0.1` (it has no auth); only the worker calls it. Before an ASR/diarize job, unload Ollama models (`keep_alive: 0`) so "one heavy GPU job at a time" holds.
- Note5 client: submit, poll with backoff, fetch result, write into the corpus atomically (`.tmp` -> `os.replace`).

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| PyYAML | 6.0.4 | Read `corpora/*.yaml`, `label/schemas/*.yaml`, `~/.kas/config.yaml` (`safe_load` only) | Always. Validate right after load with pydantic models. Use ruamel.yaml (0.19.1) only if `kas config set` must rewrite files while preserving comments. |
| python-dotenv | >=1.2.2 (transitive via pydantic-settings) | Parse `<secrets_dir>\.env.<system>` with `dotenv_values()` | Always for secrets; **never** `load_dotenv()` into `os.environ` (secrets must not leak to child processes or logs). |
| numpy | 2.5.5 (needs Python >=3.12) | Embedding matrix + cosine/dot search; RRF fusion | Phase 4. Store float32 BLOB per chunk, load the corpus matrix once per process. Fine to ~1e5-1e6 chunks. |
| tenacity | 9.2.1 | Retry/backoff for connector and job-poll calls | Connectors (1-2 requests, pauses, stop on 401 = non-retryable) and gpud client. |
| rich | 15.0.0 (via Typer) | Progress bars, tables in CLI | Interactive runs only; detached runs log plain text to the corpus log folder. |
| Playwright | 1.65.2 | One-time login capture for Curseduca (persistent browser profile) | Phase 3 only, optional extra `kas[curseduca-login]`. After login, extract bearer + api key from localStorage into the secrets dir and use httpx2 for everything else. Spike first (see Gaps). |
| yt-dlp | 2026.11.23 | HLS download fallback if the platform MP4 link fails | Phase 3 fallback only; primary is the `download.url` MP4 with Range resume + size check, second is `ffmpeg -i playlist.m3u8 -c copy`. |
| pytest | 9.2.0 | Tests | Always. |
| hypothesis | 6.170.x | Property tests for idempotency (dedup, chunking, cursor resume) | Core/media phases; high value for the "reruns never duplicate" guarantee. |
| pywin32 | 312 (pulled by `mcp` on Windows) | Transitive | Do not import directly. |

### Development Tools

| Tool | Version | Purpose | Notes |
|------|---------|---------|-------|
| ruff | 0.17.6 | Lint + format (replaces black/isort/flake8) | `target-version = "py312"`. |
| mypy | 2.4.1 | Type check | Strict on `core/` and `gpu/` job models; lenient elsewhere. Skip `ty` (0.0.x, pre-stable). |
| pytest + stdlib `unittest.mock` | - | Mocking HTTP via `httpx2` MockTransport or a throwaway local Starlette app | `respx` targets httpx, not httpx2: do not assume it works. |
| MCP Inspector (`mcp dev server.py` needs the `cli` extra) | - | Manual tool testing | Dev-only; production install uses plain `mcp`. |

## Installation

# Note5 (no GPU): light install, no torch

# DCS4 (RTX 4090): GPU extra, torch from the CUDA index

# pyproject.toml (shape only)

## Config Layering (flag > env > `~/.kas/config.yaml` > default)

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
