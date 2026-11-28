# Feature Research

**Domain:** Local-first knowledge assimilation engine (sources -> searchable, labeled, citable corpus) exposed via CLI + MCP; first source = video course (Curseduca / Smart Academy)
**Researched:** 2026-11-28
**Confidence:** MEDIUM (project docs and GTM-proven pipeline are HIGH; competitor/market claims come from blog and README-grade web sources, MEDIUM-LOW, and are used only to calibrate expectations)

## Framing

KAS is not a consumer product. Its "users" are (1) the owner running assimilation unattended and (2) AI-assisted projects (CIM first) that call `search`/`cite`/`facts`/`lesson` over MCP. "Table stakes" therefore means: what a downstream agent or the owner will treat as broken if missing. The differentiator is already stated in Core Value: **every fact citable to its exact source span, and reruns never duplicate or lose work.** Most of the market (NotebookLM, RAG-over-folder MCP servers, meeting-note tools) stops at chunk-level citation; KAS goes to fact-level, frame-level citation with verification.

## Feature Landscape

### Table Stakes (Users Expect These)

Missing any of these = the corpus cannot be trusted or consumed.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Idempotent, resumable ingestion (cursor, per-item completion markers, atomic `.tmp` -> replace writes, lock files) | Long unattended runs (~30 h audio, 40-50 GB) will be interrupted; reruns must not duplicate or lose work (Core Value) | MEDIUM | Extract from GTM `assimilate.py`. Completion marker pattern (e.g. `index.json` written last) is the proven mechanism. |
| Source registry + runs with heartbeat | Need to know what was ingested, from where, when, and whether a run is alive | LOW | `source_system` + `runs` tables; generalize from GTM. |
| Provenance on every item/derived artifact | Citations are meaningless without a stable chain item -> source URL/lesson id -> blob hash | MEDIUM | Also record producer metadata (model, version, params) on derived artifacts so results are reproducible and relabelable. |
| SHA-256 blob repo with dedup + verify pass | Videos are kept; duplicate downloads and re-labeling waste disk and GPU (GTM saved ~64%) | MEDIUM | Extract `repo.py`. Verify must detect missing/corrupt blobs. |
| Preflight disk-space check before bulk download | Main course alone approaches Note5's 85 GB free; a mid-run disk-full corrupts state | LOW | Per-corpus root override is the escape hatch. |
| Polite, safe connector behavior (read-only, 1-2 concurrent requests with pauses, clean stop on 401, never log tokens) | Platform session can expire or flag the account; secrets must never leak | MEDIUM | Guard failure on any write call; secrets only from the per-machine dir, missing file = clear error, never a prompt. |
| Registry reconciliation vs. the source's own listing (counts match courses page) | "Fully assimilated" must be provable; silent gaps are the classic failure of scrapers | LOW | Phase 6 done-when. Only courses shown on the user's courses page (exclude e.g. class 43). |
| Audio extraction (mono 16 kHz Opus) | Standard ASR pre-step, ~14 MB/h | LOW | GTM proven. |
| ASR with word-level timestamps, VAD, language auto-detect | Timestamps are the basis of `@mm:ss` citations; wrong-language forcing translates audio (GTM finding) | MEDIUM (ops), LOW (code) | faster-whisper large-v3 (not turbo: 6-18% wrong Portuguese words). Runs on DCS4. |
| Timestamped segments persisted structurally (not only as flat text) | Every chunk, fact and hit must map back to start/end seconds; `lesson.md` alone cannot be queried | MEDIUM | Store segments/words with t_start/t_end in the DB; `lesson.md` is a rendered view, not the source of truth. |
| Keyframe extraction with timestamps | Slides, legal articles and formulas shown on screen are part of the content; frames are half of the stated citation form | MEDIUM | scene > 0.12 + 1 per 5 min, max width 1280, `index.json` with times. GTM proven. |
| `lesson.md` rendering (transcript with frames inline at timestamps) | Human-readable, diffable, greppable artifact; also what an agent reads when it wants a whole lesson | LOW | Derived and regenerable. |
| Keyword search (FTS5) that works for Portuguese | Exact terms (law numbers, names, figures) are poorly served by embeddings alone | LOW | Use `unicode61` with `remove_diacritics`; FTS5 porter stemmer is English-only, so do not rely on stemming for Portuguese (hybrid semantic search compensates). |
| Semantic search (bge-m3 embeddings) fused with keyword search | Pure FTS misses paraphrase; pure vectors miss exact tokens; hybrid is the 2025-26 baseline for KB tools | MEDIUM | RRF over FTS5 rank + vector rank (no score normalization needed). Brute-force vector scan is fine at personal-corpus scale (tens of thousands of chunks). |
| Search results always carry a citation payload (corpus, item id, lesson/module, `t`, frame ref, source URL/path) | Citable answers are the product; every KB-MCP tool surveyed returns source ids/paths with hits | LOW | Define one citation schema early; every tool reuses it. |
| MCP tools `search`, `cite`, `facts`, `lesson` + CLI parity | Stated v1 access contract | MEDIUM | Add small read-only helpers: `outline` (module/lesson tree) and corpus `status`/`list`. Keep the tool surface narrow and read-only. |
| Bounded MCP responses (limit param, snippet caps, pagination) | Agents burn context; unbounded hits make the tool unusable | LOW | Return snippets + ids; full text via `lesson`/`cite`. |
| Structured label extraction against a per-corpus JSON schema, validated | Facts must be machine-consumable (`{text, src, t, frame?}`), not free prose | MEDIUM | Label engine + `course-auction` schema; reject/retry invalid JSON; local model first (qwen3:14b on DCS4). |
| Per-corpus isolation (one DB + one repo per corpus; no hardcoded paths) | Privacy constraint: company and personal never mix | LOW | Resolution order flag > env > machine config > default. |
| Failure handling: per-item retry, quarantine of failed items, run report | One bad lesson must not stall 149 | LOW-MEDIUM | `status` shows pending/failed/done by stage. |
| Machine-readable progress/status per stage | Detached long runs need observability without reading logs | LOW | `kas status <corpus>`; logs under corpus folder. |
| Remote GPU job submission with single heavy job at a time | Note5 has no GPU; concurrent heavy jobs hurt long-doc throughput (0.81x) | HIGH | Phase 5 formalizes; earlier phases can use a simple manual/SSH submit. Biggest infra risk. |

### Differentiators (Competitive Advantage)

Aligned with Core Value (fact-level citation + idempotency). Do not differentiate on everything.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Fact-level citations with grounding verification | Most tools cite a chunk; KAS cites each extracted fact to `@mm:ss` + frame and checks it. A fact whose `t` falls outside the cited transcript window or whose text is unsupported is rejected or flagged | MEDIUM | Extend fact shape to `{id, text, src, t_start, t_end, quote, frame?, type}`. `quote` = verbatim transcript snippet enabling a cheap lexical/semantic support check. Biggest quality lever against hallucinated facts. |
| `cite` resolves a fact/hit id to the full evidence bundle (transcript window, frame image, deep link to lesson at `t`) | Lets a calling agent show/verify evidence without re-searching | MEDIUM | MCP can return image content for the frame; also return Curseduca lesson URL + offset. |
| Domain-specific label schemas (`course-auction`: legal_refs, procedures, checklists, figures_formulas, risks, CIM field links) | Structured, queryable knowledge (e.g. "all legal refs for desocupacao") beats generic summaries; CIM links tie facts to downstream fields | MEDIUM | `facts` tool filters by type, module, lesson. Schema is data (YAML), engine shared. |
| Contextual chunk enrichment before embedding (prepend module/lesson title and a short situating line) | Cheap, well-known retrieval gain for chunks that lose meaning out of context | LOW | Embed enriched text, store/return the raw chunk. Chunk on segment boundaries so every chunk keeps t_start/t_end. |
| Idempotent relabel/re-embed keyed by (content hash, schema version, model, prompt hash) | Change a schema or model and only affected items recompute; supports iterating on labels without fear | MEDIUM | Extension of idempotency to derived layers. |
| Frame understanding (OCR/VLM description of keyframes, included in index and facts) | Slides, tables, formulas and legal text on screen are often not spoken; makes frames searchable | HIGH | Defer to v1.x unless transcript-only facts prove insufficient. Needs GPU queue (VLM). |
| ASR vocabulary biasing (glossary of domain terms/names as initial prompt/hotwords) | Names, numbers and legal terms are the errors that matter (GTM turbo finding) | LOW-MEDIUM | Per-corpus glossary in `corpora/<corpus>.yaml`; measure on a few lessons before committing. |
| Diarization only where needed (immersions/multi-speaker) | Course lessons are mostly single-speaker; speaker labels matter for Q&A recordings | MEDIUM | pyannote on DCS4 for immersions only; gate by corpus/item config. |
| Cost/privacy guardrails: local-first, paid API only after preflight + estimate + cap + approval | Avoids surprise spend and data leaving the machine | LOW-MEDIUM | Enforced in the label/ASR job submit path, not by convention. |
| Retrieval golden set (small list of queries with expected lessons/times) | Detects regressions when chunking, embedding or fusion changes; the "desocupacao procedure" query is the seed | LOW | Run via CLI `kas eval`. Cheap insurance. |
| Hierarchy navigation (`outline`, module/lesson summaries) | Lets an agent scope search ("only module 04") and orient before querying | LOW-MEDIUM | Summaries come from the label engine. |
| Source-agnostic core contract (8-stage assimilation) so mail/files/ERPs reuse registry, repo, label, access | The long-term reason KAS exists vs. one-off scripts | MEDIUM (design) | Generalize only when a second corpus needs it; do not abstract ahead of GTM migration. |
| Derived-state rebuildability (DB indexes/embeddings rebuildable from repo + segments + labels) | Same principle as plain-file-first KBs; safe to change embedding model | MEDIUM | `kas reindex <corpus>`; makes embedding-model upgrades non-events. |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Web UI / dashboard / graph browser | Feels like a "real" product | Explicit v1 non-goal; large surface for a single-user tool | CLI + MCP; `lesson.md` files open in any editor/Obsidian. |
| Built-in chat / answer synthesis in KAS | NotebookLM-style Q&A is the headline feature of competitors | Couples retrieval to an LLM, hides provenance, duplicates what the calling agent already does | Retrieval returns evidence + citations; the caller synthesizes. |
| Audio/video overviews, podcasts, mind maps, flashcards | Popular in NotebookLM-class tools | Not retrieval; no citation value | Out of scope entirely. |
| Knowledge graph / GraphRAG in v1 | Sounds like richer reasoning | Heavy extraction cost, new failure modes, unproven value for a ~150-lesson corpus | Typed facts + `cross-references` via CIM field links; revisit if queries need multi-hop. |
| Cross-encoder reranker in v1 | Standard "production RAG" checklist item | Little evidence it beats RRF at this scale; adds GPU contention | RRF first; add only if the golden set shows ranking failures. |
| Separate vector DB server (Qdrant, Weaviate, Chroma) | Common in tutorials | Extra service to run and keep consistent per machine; corpus is small | SQLite FTS5 + vectors in the same per-corpus DB. |
| Real-time screen/meeting capture (Rewind/screenpipe-style) | Natural "next source" | Different problem (continuous capture, heavy privacy burden) | Batch ingestion of files/recordings; revisit as a connector later. |
| Multi-user auth, sharing, permissions, cloud sync | Team-knowledge products have them | Single owner, local files, privacy by corpus separation | Corpus isolation + per-machine config. |
| Writable MCP tools (edit/delete items, trigger downloads) | "Let the agent fix things" | Violates read-only source rule; risk of corrupting a corpus mid-run | MCP is read-only; mutations only via CLI by the owner. |
| Turbo/fast ASR models, or forcing `language=pt` | Speed | Measured 6-18% wrong Portuguese words; forcing translates English audio | large-v3 + auto-detect, as decided. |
| Auto-fetching courses the user's page does not show (class 43) | "Completeness" | Out of scope, terms/access risk | Reconcile strictly against the user's courses page. |
| DRM circumvention or redistributing course material | Convenience | Platform has no DRM here, but use is personal offline only; terms apply | Personal local corpus; never publish; check platform terms. |
| Generic connector plugin framework up front | Anticipates mail/ERP/ads | Abstraction before a second consumer; speculative | Extract from GTM, generalize when the second corpus needs it. |
| Auto-translating transcripts/facts to English | Project language is English | Loses exact Portuguese terms (legal refs, names) that search needs | Keep source language in content; English only for code/docs/identifiers. |
| OCR/VLM on every frame by default | Maximum coverage | GPU cost and noise; most frames are redundant | Only selected keyframes, and only after v1 evidence of need. |

## Feature Dependencies

```
Registry + runs (heartbeat/cursor)
    └──requires──> Config resolution (corpus root, secrets dir)
    └──requires──> Atomic write + lock conventions

Blob repo (SHA-256, dedup, verify)
    └──requires──> Registry
         └──enables──> Dedup-before-label, relabel idempotency

Curseduca connector (session reuse, lesson tree, watch/video metadata, download)
    └──requires──> Registry + Repo + Disk preflight + Polite-pace/401 guard
         └──enables──> Registry-vs-courses-page reconciliation

Media: audio + keyframes + ASR (+ diarize for immersions)
    └──requires──> Repo + Remote GPU submit (manual first, queue later)
         └──enables──> Segment store (t_start/t_end) ──> lesson.md, chunking

Segment store
    └──requires──> ASR word/segment timestamps
         └──enables──> FTS5 index, embeddings, fact grounding, cite

Label engine + schema
    └──requires──> Segment store + (GPU model access) + Dedup
         └──enables──> facts tool, outline/summaries, grounding verification

Embeddings (bge-m3) ──enhances──> FTS5 (hybrid via RRF)
Contextual chunk enrichment ──enhances──> Embeddings
Fact grounding verification ──requires──> Segment store + quote field in facts
cite (evidence bundle) ──requires──> Segment store + Keyframes index + connector URL metadata

MCP/CLI access (search, cite, facts, lesson, outline)
    └──requires──> FTS5 + Embeddings + Labels + one shared citation schema

GPU queue (Phase 5) ──enhances──> Media, Label, Embed (replaces manual submit)

Frame OCR/VLM ──requires──> Keyframes + GPU queue ──conflicts──> "one heavy GPU job" if run concurrently with ASR/labeling
Cross-encoder reranker ──conflicts──> GPU contention with labeling (and unproven value)
Writable MCP ──conflicts──> read-only source rule
```

### Dependency Notes

- **Segment store before everything downstream:** chunking, FTS, embeddings, facts and citations all need t_start/t_end. Persisting only `lesson.md` or flat text forecloses fact-level citation and forces re-transcription.
- **Citation schema is a cross-cutting dependency:** define it once (corpus, item_id, lesson, module, t_start, t_end, frame, source_url, blob_hash) in the Core phase so connector, media, label and MCP all emit the same shape.
- **Fact `quote` field must be decided before the label schema is frozen:** adding it later means relabeling the whole course on the GPU.
- **Connector and Media are independent until Phase 3:** Media can be proven on a local MP4 (Phase 2) before the Curseduca session work, reducing risk on the platform-dependent part.
- **GPU queue is an enhancer, not a blocker for v1 correctness:** a simple "submit and wait" to DCS4 with a lock file is enough for the first lessons; the queue becomes necessary before the full-course run and before a second corpus.
- **Frame OCR/VLM and reranking conflict with the one-heavy-GPU-job rule:** they can only run through the queue.

## MVP Definition

### Launch With (v1) — maps to PLAN Phases 0-6

- [ ] Config resolution + secrets dir + corpus YAML — portability constraint
- [ ] Registry, runs/heartbeat/cursor, blob repo (dedup + verify), atomic writes/locks — idempotency (Core Value)
- [ ] Citation schema (shared) — Core Value
- [ ] Media pipeline: Opus audio, keyframes + `index.json`, large-v3 ASR with auto-detect, segment store, diarization for immersions
- [ ] Curseduca connector: session reuse, lesson tree, watch/video metadata, size-checked download, disk preflight, polite pacing, clean 401 stop
- [ ] `lesson.md` generation (frames inline)
- [ ] FTS5 (diacritics-insensitive) + bge-m3 embeddings + RRF hybrid, contextual chunk enrichment
- [ ] Label engine + `course-auction` schema with fact shape `{text, src, t, frame?}` plus `t_end` and `quote`; schema validation and grounding check
- [ ] CLI + MCP: `search`, `cite`, `facts`, `lesson` (+ `outline`, `status`)
- [ ] Remote GPU submit with single-job queue before the full-course run
- [ ] Full course run with registry-vs-page reconciliation and verify pass
- [ ] Golden query set (seeded with the "desocupacao procedure" query)

### Add After Validation (v1.x)

- [ ] Frame OCR/VLM descriptions — trigger: facts miss on-screen-only content in golden queries
- [ ] ASR glossary biasing — trigger: recurring misrecognized domain terms in spot checks
- [ ] Idempotent relabel by schema/model/prompt version — trigger: first schema revision after full-course labeling (consider pulling into v1 if the label schema is still moving)
- [ ] `kas reindex` / embedding-model swap — trigger: better multilingual embedding model or chunking change
- [ ] Module/lesson summaries in `outline` — trigger: agents struggle to scope queries

### Future Consideration (v2+) — beyond v1 milestone

- [ ] GTM `infonova` migration (Phase 7) — only after GTM's live runs finish
- [ ] APEX and other corpora (Phase 8) — owner/content undecided
- [ ] Additional connectors (mail, SharePoint/OneDrive/Drive, Omie, ads) — generalize connector contract when a second one is built
- [ ] Cross-encoder reranking, graph-style relations — only if retrieval eval shows a need
- [ ] Optional paid/cloud labeling path — with preflight, estimate, cap and approval

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Idempotent/resumable runs, registry, repo | HIGH | MEDIUM | P1 |
| Shared citation schema | HIGH | LOW | P1 |
| Segment store with timestamps | HIGH | MEDIUM | P1 |
| ASR large-v3 + auto-detect | HIGH | MEDIUM | P1 |
| Keyframes + `lesson.md` | HIGH | LOW-MEDIUM | P1 |
| Curseduca connector + safety guards | HIGH | MEDIUM-HIGH | P1 |
| FTS5 + hybrid semantic search | HIGH | MEDIUM | P1 |
| Label engine + `course-auction` + validation | HIGH | MEDIUM | P1 |
| Fact grounding verification (`quote`, `t_end`) | HIGH | MEDIUM | P1 |
| MCP + CLI (`search`/`cite`/`facts`/`lesson`) | HIGH | MEDIUM | P1 |
| Registry reconciliation + verify pass | HIGH | LOW | P1 |
| GPU single-job queue | MEDIUM-HIGH | HIGH | P1 (by full-course run) |
| Contextual chunk enrichment | MEDIUM-HIGH | LOW | P1 |
| Golden query set | MEDIUM | LOW | P1 |
| `cite` with frame image + deep link | MEDIUM-HIGH | MEDIUM | P1-P2 |
| Diarization (immersions) | MEDIUM | MEDIUM | P2 |
| ASR glossary biasing | MEDIUM | LOW-MEDIUM | P2 |
| Relabel idempotency by version | MEDIUM | MEDIUM | P2 |
| Frame OCR/VLM | MEDIUM | HIGH | P2-P3 |
| `outline` summaries | MEDIUM | LOW-MEDIUM | P2 |
| Reranker, graph, UI, chat | LOW | HIGH | P3 / do not build |

**Priority key:**
- P1: Must have for launch
- P2: Should have, add when possible
- P3: Nice to have, future consideration

## Competitor Feature Analysis

| Feature | NotebookLM-class (source-grounded assistants) | KB-over-MCP servers (Basic Memory, local-knowledge/SQLite-FTS5 servers) | Video-RAG projects (VidChain, Mixpeek recipe, video-query-rs) | Our Approach |
|---------|----------------|----------------|----------------|--------------|
| Ingest sources | PDFs, Docs, URLs, YouTube, audio; cloud, manual upload | Local markdown/text files; watcher reindex | Video with ASR + keyframes + OCR | Automated connectors (Curseduca first), idempotent, local |
| Citations | Inline links to source passage | Source id/path per hit | Timestamp/frame per snippet | Fact-level `@mm:ss` + frame, grounding-checked |
| Search | Source-restricted chat | BM25 + vector hybrid, narrow tool surface | Hybrid + VLM | FTS5 + bge-m3 RRF, no LLM in retrieval |
| Structured extraction | Summaries, study guides | Mostly none | Entities/temporal graph (VidChain) | Per-corpus schemas (legal refs, procedures, checklists, CIM links) |
| Access for other agents | Product UI (limited programmatic) | MCP (primary interface) | Library/API | MCP + CLI, read-only, multi-corpus |
| Run location | Cloud | Local | Local or cloud | Local-first; GPU job offload to own DCS4 |
| Idempotency/provenance | Opaque | Files are source of truth | Varies | Explicit: run registry, SHA-256 blobs, derived-state rebuildable |
| Generated media (audio/video overviews) | Yes (headline) | No | No | Deliberately no |

Takeaway: the gap KAS fills is "automated, idempotent, fact-level-cited ingestion of a specific platform's video content into an agent-consumable corpus." None of the surveyed tools combine platform connectors, timestamp/frame-level fact citation and a read-only MCP, so scope discipline matters more than feature count.

## Sources

- Project: `C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md` and `PLAN.md` (GTM-proven pipeline, constraints, findings) — HIGH
- [NotebookLM features guide (DigitalOcean)](https://www.digitalocean.com/resources/articles/what-is-notebooklm), [TechCrunch on NotebookLM sources](https://techcrunch.com/2024/09/26/googles-notebooklm-enhances-ai-note-taking-with-youtube-audio-file-sources-sharable-audio-discussions) — MEDIUM-LOW (secondary/SEO-grade; used only to characterize competitor scope, citations and overview features)
- [Video RAG pipeline (Mixpeek)](https://www.mixpeek.com/recipes/video-rag-pipeline), [Video RAG for long videos (LearnOpenCV)](https://learnopencv.com/video-rag-for-long-videos/), [VidChain on PyPI](https://pypi.org/project/VidChain/), [video-query-rs](https://github.com/jo32/video-query-rs) — MEDIUM-LOW (project pages; confirms shared timestamp between transcript chunk and nearest keyframe is the citation pattern)
- [mcp-kb on PyPI](https://pypi.org/project/mcp-kb/), [Basic Memory AI assistant guide](https://glama.ai/mcp/servers/@basicmachines-co/basic-memory/blob/3a2b80b7e9c35f5487d1cc330c60f727b6bf893a/docs/ai-assistant-guide-extended.md), [Knowledge Base MCP Server](https://cdn.jsdelivr.net/gh/jeanibarz/knowledge-base-mcp-server@main/README.md) — MEDIUM-LOW (README-grade; narrow tool surface, files/blobs as truth, source ids per hit)
- [Hybrid RAG: SQLite FTS5 + sqlite-vec + RRF](https://dev.to/soytuber/building-a-hybrid-rag-in-200-lines-sqlite-fts5-sqlite-vec-rrf-38h1), [Simon Willison on hybrid FTS + vector search in SQLite](https://simonwillison.net/2024/Oct/4/hybrid-full-text-search-and-vector-search-with-sqlite/) — MEDIUM (practitioner guidance; RRF avoids score calibration; reranker benefit unproven in this setting)
- Background knowledge (not re-verified this session): Anthropic "contextual retrieval" technique (prepend situating context to chunks before embedding); FTS5 `porter` tokenizer is English-only — MEDIUM

## Open Questions for Requirements

- bge-m3 chunk size "1500 / overlap 200": characters or tokens? Decide and align chunk boundaries to segment boundaries so each chunk keeps t_start/t_end.
- Exact fact shape: adopt `t_end` and `quote` (and a stable fact id) before the `course-auction` schema is frozen.
- Whether to bring relabel idempotency (versioned labels) into v1 if the schema is expected to churn during Phase 4.
- Whether `cite` should return frame images inline over MCP or only paths (client support varies).

---
*Feature research for: local-first knowledge assimilation engine (video-course corpus first)*
*Researched: 2026-11-28*
