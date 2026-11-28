# KAS — Knowledge Assimilation: project plan

2026-11-28 · v02 (fast-first on DCS4) · seed plan for a new project (start with `/gsd-new-project` and this file as input)

## 1\. Purpose

One engine that turns any source (file stores, mailboxes, ERPs, ad platforms, course platforms, recordings) into a searchable, labeled, citable corpus. Every project (GTM, CIM, APEX, others) consumes a corpus instead of building its own ingestion.

**Goals**

*   Assimilate once, reuse everywhere: no duplicated ingestion, transcription or labeling code across projects.
*   Separate corpora per domain (company data never mixes with personal data), shared code and tooling.
*   Every fact is citable back to its source (file, message, or video `@mm:ss` / frame).
*   Idempotent, resumable, unattended runs on DCS4 (RTX 4090).

**Non-goals (v1)**

*   No UI beyond CLI + MCP read access.
*   No rewrite of GTM's working code: extract and generalize it.
*   No cloud processing by default (local GPU first; paid APIs only after a preflight and a cost cap).

## 2\. Origin: what GTM already proved (DCS4, `D:\Projects\GTM-Strategy-Execution`)

| Area | Proven in GTM | Reuse |
| --- | --- | --- |
| Assimilation standard | 8 stages: connect → stage raw → records → files → repo → noise → report/verify → facts (`ARCHITECTURE.md`) | Becomes the KAS core contract |
| Registry and runs | `source_system` row per (system, company); `runs` row with heartbeat; cursor for incremental reruns (`tools/index/assimilate.py`) | Core |
| Repo | SHA-256 blob store, dedup against everything held, verify pass (`tools/index/repo.py`, `C:\InfonovaRepo`) | Core |
| Audio | Mono 16 kHz Opus 32 kbit/s (~14 MB/h), SHA-256, duration via ffprobe (`tools/youtube/takeout_audio.py`) | Media module |
| Keyframes | ffmpeg keyframe-only decode, `scene > 0.12` + 1 frame / 5 min, max width 1280, `index.json` with timestamps written last as completion marker | Media module |
| Transcription | faster-whisper **large-v3**, int8\_float16, batched (8), VAD, word timestamps, **language auto-detect**, repeat-segment flags (`transcribe.py`) | Media module |
| Diarization | pyannote `speaker-diarization-community-1`, resident `--watch` worker, speaker per word/utterance (`diarize.py`) | Media module |
| Registration | Transcripts as `items` (kind `transcript`) + FTS5 `content`; companions (json, diar, audio, frames) as items (`register.py`, `frames_repo.py`) | Core |
| Search | bge-m3 embeddings via Ollama, chunk 1500 / overlap 200 (`tools/index/local/embed.py`) | Core |
| Labeling | Local qwen3:14b JSON-schema output; routing manifest / short / triage; Haiku Batch for short items (`describe.py`, `haiku_prod.py`) | Label engine + per-corpus schemas |
| Ops | Atomic writes (`.tmp` → replace), lock files, `PAUSE_DB` flag, detached long runs with logs, supervisor/lane sessions | Core conventions |

**Findings to keep as rules**

*   large-v3-turbo is 3.4x faster but wrong on 6–18% of Portuguese words (names, numbers): **keep large-v3**.
*   Forcing `language="pt"` translates English audio into Portuguese: **always detect**.
*   GPU sharing helps short items (1.16x) but hurts long-document labeling (0.81x): **one heavy GPU job at a time**, via a queue.
*   Dedup by SHA-256 before labeling: GTM cut ~64% of file work this way.
*   Any paid/API job: preflight against current docs, cost estimate, cap, user approval.

## 3\. Architecture

```
KAS (code, one repo; Note5 for now)        Data, per machine (per corpus)
├── core/        registry, runs, repo,     <KAS_CORPUS_ROOT>\<corpus>\   (default C:\KAS)
│                items/content/FTS, noise    ├── kas.db          (SQLite: items, messages, content FTS5,
├── connectors/  sharepoint, onedrive,       │                     embed, describe, runs, source_system)
│                gdrive, mail, omie, ads,    ├── raw\<system>\   (staged API pages / downloads)
│                takeout, curseduca, ...     ├── media\          (audio, transcripts, frames)
├── media/       audio, keyframes, ASR,      └── repo\           (SHA-256 blob store)
│                diarize
├── label/       engine + schemas/*.yaml
├── gpu/         single job queue (DCS4)
├── access/      CLI + MCP server (search, cite, facts)
└── corpora/     <corpus>.yaml (sources, schema, tiers, noise rules, paths)
```

**Corpora (initial)**

| Corpus | Owner project | Content | Privacy |
| --- | --- | --- | --- |
| `infonova` | GTM | Existing GTM DB + `C:\InfonovaRepo` (migrated later, see Phase 5) | Company (Infonova / Plenty) |
| `learning` | CIM (+ personal) | Smart Academy / Imobeduc courses, later other courses | Personal |
| `apex` | SFL-Apex | TBD | TBD |

**Rules**

*   One DB + one repo per corpus. Code never hardcodes a corpus path; it reads `corpora/<corpus>.yaml`.
*   KAS runs on several machines. The corpus location (`KAS_CORPUS_ROOT`) defaults to `C:\KAS` and is set per machine, in this order: `--corpus-root` CLI flag > `KAS_CORPUS_ROOT` env var > machine config (`~/.kas/config.yaml`) > default `C:\KAS`. Paths in `corpora/<corpus>.yaml` are relative to that root. A corpus may override its own root in the machine config (e.g. a large corpus on another drive).
*   Secrets only in `<KAS_SECRETS_DIR>\.env.<system>` (outside every repo and every corpus folder), never printed or committed. `KAS_SECRETS_DIR` is set per machine with the same order as the corpus root: `--secrets-dir` CLI flag > `KAS_SECRETS_DIR` env var > machine config (`~/.kas/config.yaml`) > default `~/.kas/secrets`. A missing secrets file is a clear error naming the expected path, never a prompt for the secret.
*   Connectors are read-only; a write call is a guard failure.
*   Generalize a piece only when a second corpus needs it.

## 4\. Label schemas

Engine is shared; each corpus declares its schema (`label/schemas/<name>.yaml`: system prompt, JSON schema, routing rules, model).

*   `gtm-sales` (from GTM `describe.py`): descr, summary, client, gtm\_value, key\_points, dossier {wants, dos, donts, pains, needs, stakeholders, incidents, renewals}.
*   `course-auction` (new, for `learning`): descr, summary, module/lesson, topics, concepts (term + definition), legal\_refs (law, article, court), procedures (ordered steps), checklists, figures\_formulas (taxes, costs, ROI), risks\_warnings, tools\_sites, examples\_cases, CIM links (which CIM property fields/stages the fact applies to). Each fact: `{text, src, t}` where `t = mm:ss` and optional `frame`.

## 5\. First new source: Smart Academy (Curseduca white-label)

Findings from the browser check (2026-11-28):

*   Portal `portal.imobeduc.com.br/m/courses?tenant=smartacademy`, Next.js SSR on Curseduca. Session auth is in the user's logged-in browser (bearer token + api key in localStorage); reuse the session, never ask for a password, never log tokens.
*   Content in view: 12 main modules (00–11, ~149 lessons), Immersion classes 38 and 39, ~20 bonus modules. Platform content list also returns courses not shown to the user (e.g. class 43): **only take what the user's courses page shows**.
*   Lesson: `clas.curseduca.pro/bff/aulas/<uuid>/watch` → title, section, description, complementaries, `videoId`.
*   Video: `player.curseduca.pro/videos/<videoId>` → `watch.hls` (Bunny Stream `playlist.m3u8`, **no DRM**), `download.url` (platform-provided MP4 link), duration, size. Captions empty.
*   Extras: `player.curseduca.pro/videos/<id>/resources` (summaries, transcriptions, mind maps, ebooks — empty on the lesson tested); Google Drive links in the sidebar.
*   Size: ~22 MB/min (lesson 1.1: 94 MB / 4:10). Main course ≈ 40–50 GB of video, ≈ 30 h audio ≈ 30 GPU-min at 64x. Immersion recordings are multi-hour.

Pipeline per lesson: lesson tree → watch metadata → video metadata → download (size check) → Opus audio + keyframes → transcribe → (diarize for immersions) → register items + content → `lesson.md` (transcript with frames inline at their timestamps) → label (`course-auction`) → embed. Video file optional after processing.

Pace: 1–2 concurrent requests with pauses; stop cleanly on 401 (session expired). Personal offline use only; check the platform's terms.

## 6\. Phases

**Approach (2026-11-28): fast first, generalize incrementally.** Most of the machinery already exists and works on DCS4 (GTM). KAS starts by running **on DCS4** with GTM's current tooling and environment: scripts are **copied** into KAS with minimal changes (paths and corpus from config, corpus DB instead of the GTM DB), never edited in place. Note5 is the development / driving machine for now. Generalization (refactor, remote GPU from other machines, generic connector contract, portability) comes in later phases, each only when needed.

| # | Phase | Output | Done when |
| --- | --- | --- | --- |
| 1 | Bootstrap on DCS4 | KAS repo checked out on DCS4; machine config (corpus root e.g. `D:\KAS`, secrets dir); GTM Python env reused (no changes to GTM); GTM scripts copied into KAS with config-driven paths; `kas --help`, `kas doctor` | Empty `learning` corpus created on DCS4; copied scripts run against it |
| 2 | First slice end to end | Minimal Curseduca fetch (token file, lesson tree, MP4 download) + copied audio/frames/transcribe/register | Smart Academy Module 01 (6 lessons) → transcripts, frames, items, FTS hit, `lesson.md` |
| 3 | Labels, search, access | `course-auction` schema via adapted `describe.py`; `embed.py`; minimal citation contract (segment ids, ms times, quote check); CLI + MCP (`search`, `cite`, `facts`, `item`) | CIM can query "desocupação procedure" and get cited facts with `@mm:ss` |
| 4 | Full first corpus | All modules, immersions (diarized), bonus | Counts match the courses page; verify pass; spot-checked citations |
| 5 | Core generalization | Extract core (corpus context, ledger, migrations, kernels/executor) from the copied scripts; harden citation contract | Same corpus rebuilds identically on the generalized core |
| 6 | Remote GPU + queue | Any machine (e.g. Note5) submits GPU work to a GPU host (e.g. DCS4); single queue across corpora | Two corpora submit jobs; they run one at a time; client sleep loses nothing |
| 7 | Connectors & portability | Generic connector contract (Curseduca as first instance); runs on several machines by config only | Second machine runs KAS with only machine config changed |
| 8 | GTM migration (next milestone) | `infonova` corpus onto KAS; GTM consumes via MCP/CLI | **Only after GTM's current transcribe/describe runs finish**; GTM renders unchanged |
| 9 | APEX + others (next milestone) | New corpora as needed | Per project |

## 7\. Constraints and guards

*   Do not modify GTM's live code or runs; copy from it.
*   No deletes or moves of source data except what a plan names.
*   Paid/API jobs: preflight, estimate, cap, user approval.
*   Long runs (> ~10 min) detached with a log under the corpus folder.
*   English for code, docs, commits, identifiers; Portuguese only inside label prompts/content where the source is Portuguese.

## 8\. Open decisions

1.  ~~Project name and location~~ Decided 2026-11-28: `KAS-Knowledge-Assimilation`, code lives on Note5 `C:\Projects\` for now. GPU-heavy stages (transcribe, diarize, label) still target DCS4; no hardcoded machine paths. Move to DCS4 later is open.
2.  ~~Data root per corpus~~ Decided 2026-11-28: default `C:\KAS\<corpus>`, configurable per machine via `KAS_CORPUS_ROOT` (see §3 Rules). Still check free space per machine before the full-course run (~40–50 GB video).
3.  Keep course videos after processing, or audio + frames only.
4.  Course scope for Phase 6: main modules only, or immersions and bonus too.
5.  APEX corpus content and owner.