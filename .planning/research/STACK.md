# Stack Research

**Domain:** Local-first knowledge assimilation engine (Python CLI + MCP server, SQLite/FTS5 corpus, media pipeline, remote GPU jobs Note5 -> DCS4, both Windows 11)
**Researched:** 2026-11-28
**Overall confidence:** MEDIUM-HIGH (versions verified against the PyPI registry on 2026-11-28; architecture choices are reasoned from verified facts; items marked LOW or "spike" need a hands-on check before the phase that depends on them)

Confidence legend: HIGH = version/fact read from PyPI API or official docs/changelog; MEDIUM = official docs partly read or reasoned from verified facts; LOW = single web source or training-data memory, verify in a spike.

## Headline Decisions

1. **Packaging:** `uv` + `pyproject.toml` + `hatchling`, src layout, one distribution `kas` with extras (`gpu`, `dev`). Note5 installs the light base (no torch). DCS4 installs `kas[gpu]`.
2. **CLI:** Typer 0.29.x. Layered config (flag > env > `~/.kas/config.yaml` > default) is done by **pydantic-settings**, not by the CLI framework.
3. **MCP:** official `mcp` SDK **2.x** (`MCPServer`), stdio transport, read-only tools. Do not use `FastMCP` 4 unless a need for middleware/composition appears.
4. **HTTP client:** `httpx2` (Pydantic's maintained continuation of httpx), because the MCP SDK 2.x already depends on it.
5. **Remote GPU:** a small **HTTP job service ("gpud") on DCS4** (FastAPI + uvicorn, bearer token, local SQLite queue, single worker, content-addressed audio upload), started as a **Scheduled Task in the interactive user session**. Not SSH, not a broker-based queue (Celery/RQ/Dramatiq/Huey).
6. **GPU libraries:** keep GTM's proven set (faster-whisper large-v3, pyannote community-1, Ollama qwen3:14b + bge-m3). **Freeze GTM's DCS4 environment first and use it as the baseline pin set**; do not chase latest torch.
7. **Search:** SQLite FTS5 (unicode61, remove_diacritics) + float32 embeddings in SQLite BLOBs searched with numpy; fuse with RRF. Defer sqlite-vec.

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

**Job semantics (the contract the roadmap should bake in):**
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

```powershell
# Note5 (no GPU): light install, no torch
winget install astral-sh.uv
cd C:\Projects\KAS-Knowledge-Assimilation
uv python pin 3.13
uv sync                      # base deps: typer, pydantic, pydantic-settings[yaml], mcp, httpx2, pyyaml, numpy, tenacity, filelock
uv tool install --editable . # global `kas` command

# DCS4 (RTX 4090): GPU extra, torch from the CUDA index
uv sync --extra gpu          # faster-whisper, pyannote.audio, torch/torchaudio (cu128), gpud deps
```

```toml
# pyproject.toml (shape only)
[project]
name = "kas"
requires-python = ">=3.12"
dependencies = [
  "typer>=0.29,<0.30",
  "pydantic>=2.14,<3",
  "pydantic-settings[yaml]>=2.16,<3",
  "mcp>=2.3,<3",
  "httpx2>=2.16,<3",
  "pyyaml>=6.0",
  "numpy>=2.5",
  "tenacity>=9.2",
  "filelock>=4.3",
]

[project.optional-dependencies]
gpu = ["faster-whisper==1.2.1", "pyannote.audio>=4.1,<4.2", "torch", "torchaudio", "fastapi>=0.165", "uvicorn>=0.55"]
curseduca-login = ["playwright>=1.65"]
dev = ["pytest>=9.2", "hypothesis>=6.170", "ruff>=0.17", "mypy>=2.4"]

[project.scripts]
kas = "kas.cli:app"

[tool.uv.sources]
torch = { index = "pytorch-cu128" }          # verify tag against DCS4 driver; mirror GTM's working versions
torchaudio = { index = "pytorch-cu128" }

[[tool.uv.index]]
name = "pytorch-cu128"
url = "https://download.pytorch.org/whl/cu128"
explicit = true
```

Note: because Note5 never syncs `--extra gpu`, it never downloads the CUDA torch wheel. Register the MCP server for Claude Code with a stdio command (`claude mcp add kas -- kas mcp serve`).

## Config Layering (flag > env > `~/.kas/config.yaml` > default)

```python
class KasSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KAS_", env_nested_delimiter="__",
                                      yaml_file=Path.home() / ".kas" / "config.yaml")
    corpus_root: Path = Path(r"C:\KAS")
    secrets_dir: Path = Path.home() / ".kas" / "secrets"
    corpora: dict[str, CorpusOverride] = {}          # per-corpus root override

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, *_):
        return (init_settings, env_settings, YamlConfigSettingsSource(settings_cls))
```

Typer global options default to `None`; the root callback builds `KasSettings(**{k: v for k, v in flags.items() if v is not None})`. Result: init (flags) > env > YAML > field default, exactly the order in PROJECT.md. Use `Path.home() / ".kas"`, not `platformdirs` (which would put config in `AppData` and contradict the spec). Treat this as the single resolver; connectors and media code receive resolved paths and never read env themselves.

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| Typer + pydantic-settings | **Cyclopts 5.5.3** (native `Env` + file config with CLI > env > file precedence) | If you want config layering for *every* command option, not just a few global paths. Rejected for now: own parser, already on major v5, smaller ecosystem; the layering need here is only 2-3 global options. Revisit if per-command config explodes. |
| Typer | Click 8.5.1 directly | If Typer's 0.x churn becomes a problem; Typer sits on Click so migration is mechanical. |
| Official `mcp` 2.3 `MCPServer` | **FastMCP 4.2.6** (standalone, builds on SDK v2; composition, middleware, proxying, auth providers, client, test harness) | If the MCP server must later be exposed remotely with auth, proxy other servers, or needs middleware. Migration from `MCPServer` is "mostly mechanical renaming" per FastMCP docs. Not needed for 4 read-only stdio tools, and it adds `fastmcp-slim` + extras. |
| MCP stdio | Streamable HTTP | If several Claude sessions on different machines must share one running server. Stdio (client spawns it) is simpler and needs no port or auth. |
| HTTP gpud on DCS4 | **SSH (Windows OpenSSH) + scp + schtasks** | If you refuse to run another service. Cost: sshd-spawned processes run outside the interactive session; WDDM GPU access from there is unreliable/unverified (see Pitfalls), and detaching long jobs over ssh on Windows is fragile. Only viable if a spike proves CUDA works over ssh on DCS4. |
| HTTP gpud | **SMB share + spool directory + resident `--watch` worker** (what GTM's diarize worker resembles) | If Note5 and DCS4 already share a stable mapped drive and you want zero new network code. Cost: SMB credential/session quirks, polling latency, atomic-rename and lock semantics over SMB are weaker, no first-class status/cancel/idempotency API. Reasonable "v0" for Phase 2 testing. |
| SQLite queue in gpud | Celery / RQ / Dramatiq / Huey / Ray / Prefect / Dagster | Never at this scale. RQ needs `fork` (no Windows); Celery has no official Windows support; Dramatiq needs Redis/RabbitMQ (no native Windows Redis); Huey's SQLite backend needs a shared file (SQLite over a network share corrupts); Ray/Prefect/Dagster are far over budget for "one job at a time". |
| numpy brute-force vectors in SQLite BLOBs | sqlite-vec 0.1.9 (pre-1.0), FAISS, Chroma, Qdrant | sqlite-vec once a corpus exceeds roughly 1e6 chunks or search latency matters (GTM's `infonova` at Phase 7). Keep the embed table schema neutral (chunk_id, model, dim, vector BLOB) so migration is a reindex. |
| faster-whisper large-v3 | large-v3-turbo, distil-large-v3, NVIDIA Parakeet/Canary (NeMo), WhisperX | Only after your own benchmark on Brazilian Portuguese course audio. GTM measured turbo at 6-18% wrong Portuguese words; the Open ASR Leaderboard (v4, March 2026) has a multilingual track worth consulting but no head-to-head PT numbers were found. NeMo models add a heavy Windows dependency. |
| httpx2 | httpx 0.29.0, requests | httpx 0.29.0 works but its maintainers show limited activity and 1.0 is dev-only; requests lacks HTTP/2 and good streaming ergonomics. If `httpx2` API surprises appear, httpx is a drop-in fallback for connector code (not for `mcp` internals). |
| PyYAML | ruamel.yaml | Only if the tool must edit YAML in place and preserve comments. |
| Direct Ollama HTTP via httpx2 | `ollama` Python client 0.6.3 | Acceptable too (it is the client in Ollama's own docs, typed responses). Direct HTTP keeps one fewer dependency and explicit control over timeouts and `keep_alive`. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| Running ASR/diarization on Note5 | Intel UHD 620; CPU large-v3 is impractically slow for ~30 h audio | gpud on DCS4 |
| Windows Service (NSSM/WinSW) or sshd child process to host the GPU worker | Session 0 non-interactive; GPU/WDDM access from there is a known problem for display-class drivers (GeForce on Windows is WDDM). LOW-confidence source, hence the spike | Scheduled Task "At log on", LogonType Interactive, on DCS4 |
| Exposing Ollama on `0.0.0.0:11434` | No authentication; any LAN host can run models and read prompts | Keep Ollama on localhost; gpud is the only LAN-facing port, with bearer token |
| Network-share SQLite (DB on SMB) | Locking is unreliable; corruption risk | DB local to the machine that owns it; sync via job API |
| `load_dotenv()` into `os.environ` for secrets | Leaks into subprocess environments and logs | `dotenv_values(path)` into an in-memory dict, passed explicitly |
| Prompting for a missing secret | Violates the project rule (clear error naming the path) | Raise `SecretsFileMissing(path)` |
| `keyring`, Windows Credential Manager | Spec says per-machine secrets dir | `<secrets_dir>\.env.<system>` |
| `language="pt"` forced in Whisper | Translates English audio into Portuguese (GTM finding) | `language=None`, store detected language + probability |
| faster-whisper `large-v3-turbo` default | 6-18% wrong Portuguese words (GTM finding) | `large-v3` |
| pyannote 3.x or pins to `use_auth_token=` | 4.x renamed it to `token`; 3.x pipelines are superseded by community-1 | pyannote.audio 4.1.x, `token=` |
| pyannote reading audio via torchcodec on Windows | Needs shared FFmpeg DLLs on the DLL path and a matching torch/torchcodec pair; Windows wheels have been the weakest platform | Decode the 16 kHz mono Opus with ffmpeg CLI to a tensor and pass `{"waveform": ..., "sample_rate": 16000}` (in-memory input is supported by 4.x) |
| `playwright`/Selenium scraping of the lesson UI | Slower, brittle; platform has a BFF JSON API | httpx2 against `clas.curseduca.pro/bff/...` after a one-time token capture |
| Storing tokens in the browser profile, repo, or logs | Secrets rules | Token to secrets dir; redact in logs |
| `mcp[cli]` in production installs | Pulls typer/dotenv for a dev inspector | Plain `mcp`; `[cli]` only in `dev` |
| Celery / RQ / Redis | See Alternatives | SQLite lease queue |
| `python -m pip` into global Python | Version drift between Note5 and DCS4 | uv + lockfile |
| Print/log to stdout inside the MCP stdio server | Corrupts the JSON-RPC stream | stderr/file logging only; set `PYTHONUTF8=1` for Portuguese text |

## Stack Patterns by Variant

**If DCS4 can be reached only intermittently (laptop on other network):**
- Keep the corpus operations queue-driven: `kas gpu submit` records the job locally first, `kas gpu sync` reconciles. Because jobs are content-addressed and idempotent, a retry after reconnect is harmless.

**If CUDA over SSH is verified to work on DCS4 and the user prefers no HTTP service:**
- Fall back to SSH + `scp`/SMB for transfer and `ssh dcs4 kas gpu run <job>`; keep the same job JSON, queue table, and idempotency keys. The Note5 client is the only part that changes.

**If KAS later also runs on DCS4 (project moved there):**
- Same package, `kas[gpu]` extra; `corpus_root` set in DCS4's `~/.kas/config.yaml`; gpud calls become local (`--local`) with no HTTP hop. The job abstraction makes this a transport switch.

**If a corpus exceeds ~1e6 chunks (infonova, Phase 7):**
- Add sqlite-vec (or move the vector index to a sidecar) behind the existing search interface; do not change the schema of `items/content`.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| faster-whisper 1.2.1 | ctranslate2 >=4,<5 (4.9.1 current) | CUDA 12 + cuDNN 9 only. Older stacks need ctranslate2 4.4.0 (CUDA12/cuDNN8) or 3.24.0 (CUDA 11). |
| ctranslate2 4.9.1 | torch built for CUDA 12.x | Mixed cuDNN 8 vs 9 DLLs cause `cudnn_ops64_9.dll` not-found errors; a torch >= 2.4 CUDA wheel bundles cuDNN 9 (third-party report, MEDIUM-LOW). Run transcribe and diarize in **separate subprocesses**. |
| pyannote.audio 4.1.1 | torch >=2.8, torchaudio >=2.8, torchcodec >=0.7, Python >=3.11 | Never mix torch/torchcodec versions off the torchcodec compatibility table; use in-memory audio to sidestep. |
| Note5 ffmpeg 9.0.2 | pyannote torchcodec | torchcodec documents FFmpeg 4-7 (secondhand); irrelevant on Note5 (no GPU work), relevant on DCS4 if you do *not* use in-memory audio. |
| mcp 2.3.0 | httpx2>=2.10, pydantic>=2.12, starlette, uvicorn, pyjwt[crypto], pywin32 (Windows) | Heavier than expected base install; acceptable. Python >=3.10 per metadata, project uses >=3.12. |
| numpy 2.5.5 | Python >=3.12 | Forces DCS4 to Python 3.12+. |
| pydantic-settings 2.16.3 | pydantic >=2.7, pyyaml via `[yaml]` | - |
| FastAPI 0.165 | starlette 1.x line, pydantic 2 | mcp requires `starlette>=0.27`; both resolve on the same lock. |

## Sources

- PyPI JSON API (queried 2026-11-28): versions, `requires_python`, `requires_dist` for typer, cyclopts, click, mcp (+ release history), fastmcp, pydantic, pydantic-settings, faster-whisper, ctranslate2, pyannote.audio, torch, torchcodec, httpx, httpx2, fastapi, uvicorn, starlette, numpy, filelock, tenacity, ruff, mypy, pytest, hypothesis, playwright, yt-dlp, sqlite-vec (HIGH)
- https://github.com/modelcontextprotocol/python-sdk and https://py.sdk.modelcontextprotocol.io/ : v2 is the current stable line, `from mcp.server import MCPServer`, stdio/Streamable HTTP/SSE (HIGH for existence; stdio `run()` call and tool annotations not shown, verify in Phase 4)
- https://gofastmcp.com/docs/getting-started/upgrading/from-mcp-sdk-v2.md : FastMCP 4 builds on SDK v2, adds composition/middleware/proxy/auth (MEDIUM)
- https://github.com/pydantic/httpx2 : continuation of httpx maintained by Pydantic (MEDIUM; no explicit httpx drop-in statement)
- https://cyclopts.readthedocs.io/en/latest/config_file.html : Cyclopts config precedence CLI > Env > file > default (MEDIUM)
- https://raw.githubusercontent.com/OpenNMT/CTranslate2/master/CHANGELOG.md : 4.6.x-4.9.x notes (cuDNN optional for Conv1d since 4.6.3, Blackwell targets in 4.9.1) (HIGH)
- https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/README.md : CUDA 12 + cuDNN 9, BatchedInferencePipeline, VAD, word timestamps, pip CUDA libs documented as Linux-only (HIGH)
- https://raw.githubusercontent.com/pyannote/pyannote-audio/main/CHANGELOG.md : 4.0/4.1 breaking changes (HIGH)
- https://docs.astral.sh/uv/guides/integration/pytorch/ : extras + explicit indexes for CUDA torch, tags cu126/cu128/cu130 (HIGH)
- https://docs.ollama.com/capabilities/structured-outputs and https://ollama.com/library/{bge-m3,qwen3} : structured output usage, model sizes (HIGH)
- Web search (LOW, used only as corroboration): Windows Session 0 / GPU driver behavior for sshd-spawned processes; torchcodec Windows wheel/FFmpeg issues; cuDNN 9 DLL errors with mismatched torch; SQLite-as-job-queue lease pattern
- Local checks on Note5: Python 3.13.14, SQLite 3.50.4 with FTS5 and loadable extensions, ffmpeg 9.0.2, OpenSSH 10.3 present, `uv` absent

## Gaps and Spikes (resolve before the phase that needs them)

| Spike | Needed by | Why |
|-------|-----------|-----|
| `pip freeze` / `uv pip list` of GTM's working DCS4 env + `nvidia-smi` driver + DCS4 Python minor | Phase 0/2 | Baseline pin set; confirms Python >=3.12 is acceptable on DCS4 and which CUDA tag (cu126/cu128) matches the driver. |
| Confirm GTM's GPU workers run in an interactive session and which supervisor starts them | Phase 5 | Validates the Scheduled-Task-Interactive design; if they already run as a service successfully, simplify. |
| `httpx2` API parity (streaming, Range, `MockTransport`, timeouts) | Phase 1/3 | Fallback is httpx 0.29.0. |
| `MCPServer` stdio `run()` signature, `readOnlyHint` tool annotations, structured output via Pydantic return types, Claude Code registration | Phase 4 | Only the README quickstart was read. |
| Curseduca login capture: Playwright persistent profile vs manual token paste into secrets file; token lifetime and refresh | Phase 3 | The "reuse logged-in browser session" requirement has no verified mechanism; Chrome's cookie/localStorage protections make direct profile reading unreliable. |
| Newer Ollama label model (qwen3 successor) vs qwen3:14b on Portuguese legal/real-estate text | Phase 4/6 | Config-only swap; benchmark once schemas exist. |
| In-memory waveform path for pyannote 4.1.1 on DCS4 (decode via ffmpeg CLI) vs torchcodec | Phase 2 | Verify both work and speed difference is negligible. |
| Windows Firewall rule (Private profile, one TCP port, Note5 IP scope) + token in `.env.gpu` | Phase 5 | Security baseline for gpud. |

---
*Stack research for: local-first knowledge assimilation engine (Python CLI + MCP, SQLite/FTS5, GPU media pipeline over LAN)*
*Researched: 2026-11-28*
