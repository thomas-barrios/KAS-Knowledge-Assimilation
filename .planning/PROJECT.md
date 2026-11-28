# KAS — Knowledge Assimilation

## What This Is

One engine that turns any source (file stores, mailboxes, ERPs, ad platforms, course platforms, recordings) into a searchable, labeled, citable corpus. Every project (GTM, CIM, APEX, others) consumes a corpus through CLI/MCP instead of building its own ingestion. Built for the user's own projects; first new source is the Smart Academy course (Curseduca white-label), feeding the CIM project.

## Core Value

Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.

## Requirements

### Validated

(None yet — ship to validate. GTM proved the approach on DCS4; see Context.)

### Active

- [ ] Scaffold: repo, `CLAUDE.md`, `ARCHITECTURE.md`, `corpora/*.yaml` format, Python env; `kas --help` runs on Note5
- [ ] Per-machine configuration: corpus root (`--corpus-root` > `KAS_CORPUS_ROOT` > `~/.kas/config.yaml` > default `C:\KAS`), per-corpus root override, secrets dir (`--secrets-dir` > `KAS_SECRETS_DIR` > machine config > `~/.kas/secrets`)
- [ ] Core: registry (`source_system`), runs with heartbeat and cursor, SHA-256 blob repo with dedup and verify, items/content/FTS5, noise rules — generalized from GTM
- [ ] Media: Opus audio, keyframes with `index.json`, faster-whisper large-v3 transcription (language auto-detect), pyannote diarization, registration as items
- [ ] Remote GPU execution: Note5 submits GPU-heavy jobs (transcribe, diarize, label, embed) to DCS4 (RTX 4090) and receives results; one heavy GPU job at a time via a queue
- [ ] Curseduca connector: reuse logged-in browser session, lesson tree, watch + video metadata, video download with size check, only courses shown on the user's courses page
- [ ] `lesson.md` per lesson: transcript with frames inline at their timestamps
- [ ] Label engine with per-corpus schemas; `course-auction` schema (facts as `{id, text, quote, seg_ids, item_id, transcript_id, start_ms, end_ms, frame_ref?, claim_by, status}`, verified at ingest)
- [ ] Search: bge-m3 embeddings (chunk 1500 / overlap 200)
- [ ] Access: CLI + MCP server (`search`, `cite`, `facts`, `lesson`)
- [ ] Full course assimilated: 12 main modules (~149 lessons), Immersion classes 38 and 39, ~20 bonus modules; registry counts match the courses page; verify pass

### Out of Scope

- UI beyond CLI + MCP — v1 non-goal
- Rewriting GTM's working code or touching its live runs — extract and generalize copies only
- Cloud/paid processing by default — local GPU first; paid APIs only after preflight, cost estimate, cap and user approval
- GTM `infonova` migration (Phase 7) — only after GTM's current runs finish; next milestone
- APEX and other corpora (Phase 8) — content and owner undecided; next milestone
- Courses the platform returns but the user's courses page does not show (e.g. class 43)

## Context

- **Origin:** GTM (`D:\Projects\GTM-Strategy-Execution` on DCS4) proved an 8-stage assimilation standard: connect → stage raw → records → files → repo → noise → report/verify → facts. Reusable pieces: `assimilate.py`, `db.py`, `repo.py`, `takeout_audio.py`, `transcribe.py`, `diarize.py`, `register.py`, `frames_repo.py`, `embed.py`, `describe.py`, `haiku_prod.py`. Full mapping in `PLAN.md` §2.
- **Findings kept as rules:** large-v3 (not turbo — 6–18% wrong Portuguese words); always detect language (forcing `pt` translates English); one heavy GPU job at a time; dedup by SHA-256 before labeling (~64% saved in GTM).
- **Machines:** Code and corpus data live on Note5 (`C:\Projects\KAS-Knowledge-Assimilation`, data `C:\KAS`) for now. Note5 has no usable GPU (Intel UHD 620), 85 GB free on C:, Python 3.13, ffmpeg 9; no Ollama. DCS4 (RTX 4090) is reachable on the network and runs GPU work. KAS may run on several machines later.
- **Smart Academy source:** Next.js portal on Curseduca; session auth in the user's browser (bearer + api key in localStorage); lessons via `clas.curseduca.pro/bff/aulas/<uuid>/watch`; video via `player.curseduca.pro/videos/<id>` → Bunny Stream HLS (no DRM) and platform MP4 link; captions empty. ~22 MB/min; main course ≈ 40–50 GB video, ≈ 30 h audio; immersions are multi-hour. Details in `PLAN.md` §5.
- **Corpora:** `learning` (v1, personal), `infonova` (GTM, later), `apex` (TBD).

## Constraints

- **Disk:** Videos are kept, and the full course may approach Note5's 85 GB free — preflight free space before each bulk download; per-corpus root override allows moving video to another drive
- **GPU:** Note5 has no GPU — all ASR/diarization/labeling/embedding goes to DCS4; one heavy GPU job at a time
- **Privacy:** One DB + one repo per corpus; company and personal data never mix
- **Secrets:** Only in the per-machine secrets dir, outside every repo and corpus folder; never printed, logged or committed; missing file = clear error, never a prompt
- **Source safety:** Connectors read-only; no deletes or moves of source data except what a plan names
- **Platform pace:** 1–2 concurrent requests with pauses; stop cleanly on 401; personal offline use only
- **Ops:** Atomic writes (`.tmp` → replace), lock files, long runs (> ~10 min) detached with logs under the corpus folder; idempotent and resumable
- **Paid jobs:** Preflight against current docs, estimate, cap, user approval
- **Language:** English for code, docs, commits, identifiers; Portuguese only inside label prompts/content
- **Portability:** No hardcoded machine or corpus paths; everything via corpus config + machine config

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Name `KAS-Knowledge-Assimilation`; code on Note5 for now | User decision; may move to DCS4 later | — Pending |
| Corpus root default `C:\KAS`, configurable per machine | KAS will run on several computers | — Pending |
| Secrets dir configurable per machine, default `~/.kas/secrets` | Same portability as corpus root | — Pending |
| GPU work runs remotely on DCS4 | Note5 has no GPU | — Pending |
| `learning` corpus data lives on Note5 | User decision, despite disk margin | ⚠️ Revisit if disk runs short |
| Keep course videos after processing | User decision | — Pending |
| v1 = Phases 0–6 (through full course) | GTM migration and APEX deferred | — Pending |
| Extract from GTM, don't rewrite | GTM code is proven | — Pending |
| faster-whisper large-v3 with language auto-detect | GTM findings | — Pending |
| Fact shape: LLM cites segment IDs, system resolves ms times, quote verified | Research: citation drift is the top risk | — Pending |
| Remote GPU via small HTTP service on DCS4 (SMB spool fallback), pulled into Phase 2 | Note5 can't verify ASR without it | — Pending |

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
*Last updated: 2026-11-28 after initialization*
