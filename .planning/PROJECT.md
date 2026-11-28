# KAS — Knowledge Assimilation

## What This Is

One generic engine that turns any source (file stores, mailboxes, ERPs, ad platforms, course platforms, recordings) into a searchable, labeled, citable corpus. Sources plug in through connectors, labels come from schemas declared as data, and GPU-heavy work runs on remote GPU workers on any host set in machine config. Every project (e.g. GTM, CIM, APEX) consumes a corpus through CLI/MCP instead of building its own ingestion. Built for the user's own projects. Nothing source-, schema- or machine-specific is hardcoded; the first instances are examples: the Smart Academy course (via the Curseduca connector, labeled with the `course-auction` schema) becomes the `learning` corpus feeding CIM, with GPU work on DCS4. Delivery is fast-first: v1 starts on DCS4 with GTM's working tooling copied into KAS, and generalization comes incrementally.

## Core Value

Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.

## Requirements

### Validated

(None yet — ship to validate. GTM proved the approach on DCS4; see Context.)

### Active

- [ ] Scaffold: repo, `CLAUDE.md`, `ARCHITECTURE.md`, `corpora/*.yaml` format, Python env; `kas --help` runs on the first run host (DCS4), later on any machine
- [ ] Per-machine configuration, no hardcoded machines or paths: corpus root (`--corpus-root` > `KAS_CORPUS_ROOT` > `~/.kas/config.yaml` > default `C:\KAS`), per-corpus root override, secrets dir (`--secrets-dir` > `KAS_SECRETS_DIR` > machine config > `~/.kas/secrets`), GPU host
- [ ] Core: registry (`source_system`), runs with heartbeat and cursor, SHA-256 blob repo with dedup and verify, items/content/FTS5, noise rules — generalized from GTM
- [ ] Media: Opus audio, keyframes with `index.json`, faster-whisper large-v3 transcription (language auto-detect), pyannote diarization for recordings flagged multi-speaker, registration as items
- [ ] Remote GPU workers: a client submits GPU-heavy jobs (transcribe, diarize, label, embed) to a GPU worker on the host set in machine config and receives results; one heavy GPU job at a time via a queue (first host: DCS4, RTX 4090)
- [ ] Connectors: one read-only connector contract (credentials file, raw staging, cursor, pacing, auth-expiry stop, download gates, terminal item states), chosen per source in corpus config; first connector: Curseduca for the Smart Academy course (user's logged-in session, lesson tree, watch + video metadata, gated video download, only courses shown on the user's courses page)
- [ ] Markdown document per media item: transcript with frames inline at their timestamps (example: `lesson.md` per course lesson)
- [ ] Label engine with schemas declared as data; facts as `{id, text, quote, seg_ids, item_id, start_ms, end_ms, frame_ref?}`, quote-verified at ingest (hardening later); first schema: `course-auction`
- [ ] Search: hybrid FTS5 + bge-m3 embeddings (chunk 1500 / overlap 200)
- [ ] Access: CLI + read-only MCP server per corpus (`search`, `cite`, `facts`, `item`) for any consumer project (first consumer: CIM)
- [ ] First corpus at scale: a whole source assimilated, registry counts reconciled against an independent source of truth, verify pass (example: `learning` = Smart Academy full course: 12 main modules (~149 lessons), Immersion classes 38 and 39, ~20 bonus modules; counts match the courses page)

### Out of Scope

- UI beyond CLI + MCP — v1 non-goal
- Rewriting GTM's working code or touching its live runs — extract and generalize copies only
- Cloud/paid processing by default — local GPU first; paid APIs only after preflight, cost estimate, cap and user approval
- GTM `infonova` migration (PLAN Phase 8) — only after GTM's current runs finish; next milestone
- APEX and other corpora (PLAN Phase 9) — content and owner undecided; next milestone
- Source items outside the user's own access scope (e.g. courses the Smart Academy platform returns but the user's courses page does not show, such as class 43)

## Context

- **Origin:** GTM (`D:\Projects\GTM-Strategy-Execution` on DCS4) proved an 8-stage assimilation standard: connect → stage raw → records → files → repo → noise → report/verify → facts. Reusable pieces: `assimilate.py`, `db.py`, `repo.py`, `takeout_audio.py`, `transcribe.py`, `diarize.py`, `register.py`, `frames_repo.py`, `embed.py`, `describe.py`, `haiku_prod.py`. Full mapping in `PLAN.md` §2.
- **Findings kept as rules:** large-v3 (not turbo — 6–18% wrong Portuguese words); always detect language (forcing `pt` translates English); one heavy GPU job at a time; dedup by SHA-256 before labeling (~64% saved in GTM).
- **Machines:** Any machine can be a client or a GPU host through machine config; KAS may run on several machines later. Current instances: Note5 holds the repo and is the development/driving machine (no usable GPU, Intel UHD 620; 85 GB free; Python 3.13; ffmpeg 9; no Ollama). DCS4 (RTX 4090) already runs GTM's full media/label stack (`D:\Projects\GTM-Strategy-Execution`, reachable as `\DCS4\D$\...`) and is the first run host: KAS is checked out there and runs with GTM's environment; `learning` data lives on DCS4 under a configured corpus root.
- **First source (example) — Smart Academy course:** Next.js portal on Curseduca; session auth in the user's browser (bearer + api key in localStorage); lessons via `clas.curseduca.pro/bff/aulas/<uuid>/watch`; video via `player.curseduca.pro/videos/<id>` → Bunny Stream HLS (no DRM) and platform MP4 link; captions empty. ~22 MB/min; main course ≈ 40–50 GB video, ≈ 30 h audio; immersions are multi-hour. Details in `PLAN.md` §5.
- **Corpora:** `learning` (v1, first corpus, personal), `infonova` (GTM, later), `apex` (TBD). Each is declared in `corpora/<corpus>.yaml`.

## Constraints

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

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Name `KAS-Knowledge-Assimilation`; repo on Note5 (dev), checked out and run on DCS4 | Machinery already exists on DCS4 | — Pending |
| Fast-first: copy GTM scripts into KAS with minimal changes, run on DCS4 with GTM's env; generalize incrementally | User: "use current tooling to start, full generalization comes incrementally" | — Pending |
| Corpus root default `C:\KAS`, configurable per machine | KAS will run on several computers | — Pending |
| Secrets dir configurable per machine, default `~/.kas/secrets` | Same portability as corpus root | — Pending |
| GPU work runs on a remote GPU host set in machine config (first: DCS4) | Note5 has no GPU; hosts must stay swappable | — Pending |
| `learning` corpus data lives on DCS4 (configured corpus root) | Runs where the tooling and GPU are; replaces earlier "data on Note5" | — Pending |
| Keep course videos after processing | User decision | — Pending |
| v1 = Phases 1–7 (first corpus fast, then generalization) | GTM migration and APEX deferred to next milestone | — Pending |
| Extract from GTM, don't rewrite | GTM code is proven | — Pending |
| faster-whisper large-v3 with language auto-detect | GTM findings | — Pending |
| Fact shape: LLM cites segment IDs, system resolves ms times, quote verified | Research: citation drift is the top risk | — Pending |
| Remote GPU from other machines (HTTP service, SMB fallback) deferred to a later generalization phase | Not needed while v1 runs on DCS4 | — Pending |
| Generic engine: connectors, schemas, hosts and consumers are config-driven; named systems are first instances | User direction at roadmap review | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-11-28 after roadmap revision (generic engine wording)*
