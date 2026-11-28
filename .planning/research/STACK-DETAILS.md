# Stack Research - Details

> Companion to [STACK.md](STACK.md). Not embedded in CLAUDE.md on purpose (context cost).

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
