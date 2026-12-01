# Roadmap: KAS — Knowledge Assimilation

## Overview

Fast-first. KAS starts on the first run host (DCS4) with GTM's working tooling copied in and GTM's environment reused, and reaches a searchable, cited first corpus (`learning`, from the Smart Academy course via Curseduca) before any refactor. Phases 1–4 deliver that corpus: bootstrap, one module end to end, labels/search/access, then the whole course verified. Phases 5–7 generalize incrementally: extract the core from the copied scripts, add remote GPU dispatch from any client machine, then a generic connector contract and multi-machine portability. Named systems (Smart Academy, Curseduca, DCS4, CIM, `course-auction`) are first instances set in config, never hardcoded. GTM migration (`infonova`) and APEX are the next milestone (PLAN.md §6 phases 8–9) and are not in this roadmap.

## Phases

**Phase Numbering:**

*   Integer phases (1, 2, 3): Planned milestone work
*   Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

*   **Phase 1: Bootstrap on DCS4** - KAS runs on the run host with GTM's env, machine config, copied scripts and an empty `learning` corpus
*   **Phase 2: First Slice End to End** - Module 01 (6 lessons) fetched, transcribed, framed, registered, searchable, with `lesson.md`
*   **Phase 3: Labels, Search and Access** - Cited facts, hybrid search, CLI + read-only MCP for consumer projects (first: CIM)
*   **Phase 4: Full First Corpus** - Whole Smart Academy course assimilated, diarized immersions, counts reconciled, verify pass
*   **Phase 5: Core Generalization** - Core and DB-free GPU kernels extracted from the copied scripts; corpus rebuilds identically; citation checks hardened
*   **Phase 6: Remote GPU and Queue** - Any client machine submits GPU jobs to the configured GPU host; one heavy job at a time across corpora
*   **Phase 7: Connectors and Portability** - Generic connector contract (Curseduca first); KAS runs on a second machine by machine config only

## Phase Details

### Phase 1: Bootstrap on DCS4

**Goal**: KAS runs on the first run host (DCS4) using GTM's existing Python environment, with per-machine config, copied GTM scripts that write only to KAS, and an empty `learning` corpus.  
**Depends on**: Nothing (first phase)  
**Requirements**: BOOT-01, BOOT-02, BOOT-03, BOOT-04, BOOT-05, BOOT-06, BOOT-07, BOOT-08  
**Success Criteria** (what must be TRUE):

1.  On DCS4, `kas --help` runs from the KAS checkout with GTM's Python environment, and GTM's env, code, DB and repo are unchanged afterwards
2.  `kas corpus init learning` creates the corpus (own SQLite DB + SHA-256 blob repo) under the configured corpus root (e.g. `D:\KAS\learning`); the root follows flag > env > `~/.kas/config.yaml` > default, and a per-corpus override moves only that corpus
3.  `kas doctor` shows where each config value came from, free space on the corpus volume, secrets presence, ffmpeg, CUDA and Ollama models; a missing secrets file is an error naming the expected path, never a prompt
4.  Every copied GTM script is listed in the extraction log (source path, GTM commit/date) and runs against the empty `learning` corpus, reading paths from config and writing only to the KAS corpus
5.  A planted test token never appears in log files, console output or ffmpeg output

**Plans**: TBD  
**Research**: Unlikely (inspect GTM's env and scripts on DCS4; no external research)

### Phase 2: First Slice End to End

**Goal**: The first slice of the first source (Smart Academy Module 01, 6 lessons) goes from the platform to registered, FTS-searchable transcripts with keyframes and a Markdown document per lesson, on DCS4.  
**Depends on**: Phase 1  
**Requirements**: FETCH-01, FETCH-02, FETCH-03, FETCH-04, FETCH-05, FETCH-06, MEDIA-01, MEDIA-02, MEDIA-03, MEDIA-05, MEDIA-06, SCALE-01  
**Success Criteria** (what must be TRUE):

1.  With a user-provided token file in the secrets dir, the Curseduca connector lists only courses shown on the user's courses page (class 43 never fetched), stages raw responses, and downloads Module 01's 6 videos, each accepted into the repo only after size, duration and SHA-256 checks
2.  Removing or expiring the token stops the run cleanly with a resume hint; an interrupted download resumes; rerunning the slice adds no duplicate items, blobs or downloads, and every lesson ends in `processed`, `no_video`, `skipped_policy` or `failed`
3.  Each Module 01 lesson has mono 16 kHz Opus audio, keyframes with `index.json`, and a faster-whisper large-v3 transcript with detected language, all registered as items in the `learning` DB
4.  An FTS search for a phrase spoken in a Module 01 lesson returns that lesson's transcript
5.  Each lesson has a `lesson.md` with its transcript and frames inline at their timestamps

**Plans**: TBD  
**Research**: Likely (Curseduca session token capture and lifetime, BFF response shape, MP4 vs HLS download, Bunny signed-URL behaviour)

### Phase 3: Labels, Search and Access

**Goal**: A consumer project (first: CIM) can query the `learning` corpus and get labeled facts and search hits cited to item, `@mm:ss`, quote and frame.  
**Depends on**: Phase 2  
**Requirements**: CITE-01, CITE-02, CITE-03, LABEL-01, LABEL-02, LABEL-03, LABEL-04, LABEL-05, ACCESS-01, ACCESS-02, ACCESS-03  
**Success Criteria** (what must be TRUE):

1.  Labeling the slice with the `course-auction` schema (declared in a YAML file, local model) yields facts whose times are resolved from cited segment IDs (integer ms), with long transcripts labeled in sections; invalid output retries once, then the item is `label_failed`
2.  A fact whose quote is not found in its cited segments is rejected and does not appear in default results
3.  `kas search` returns hybrid FTS + vector hits for accented and unaccented queries, each with item, `@mm:ss`, quote and frame; `kas cite`, `kas facts`, `kas item` and `kas status` work on the corpus
4.  From CIM, the read-only MCP server answers `search`, `cite`, `facts` and `item` with bounded UTF-8 responses and exposes no write tools
5.  `kas eval` runs the corpus golden query set, and "desocupação procedure" returns cited facts at `@mm:ss`

**Plans**: TBD  
**Research**: Likely (local label model on Portuguese legal text, sectioning vs context window, MCP Python SDK 2.x server API, bge-m3 context settings)

### Phase 4: Full First Corpus

**Goal**: The whole first source (Smart Academy: 12 main modules, immersions 38 and 39, bonus modules) is assimilated into `learning`, reconciled against the user's courses page, and verified.  
**Depends on**: Phase 3  
**Requirements**: MEDIA-04, SCALE-02, SCALE-03, SCALE-04, SCALE-05  
**Success Criteria** (what must be TRUE):

1.  All 12 main modules (~149 lessons), immersion classes 38 and 39, and ~20 bonus modules are fetched, transcribed, labeled, embedded and searchable, with videos kept
2.  Immersion recordings are diarized and their transcripts show speaker turns
3.  Item counts per module match the rendered courses page, and every item has a terminal state
4.  `kas verify` passes on the full corpus (blob hashes, transcript coverage, FTS parity)
5.  About 25 hand-picked citations play back at their `@mm:ss` and show the quoted content

**Plans**: TBD  
**Research**: Maybe (immersion speaker counts, multi-hour memory and runtime, labeling of multi-hour transcripts)

### Phase 5: Core Generalization

**Goal**: The copied GTM scripts are replaced by an extracted KAS core and DB-free GPU kernels, and the `learning` corpus rebuilds identically on it with hardened citation checks.  
**Depends on**: Phase 4  
**Requirements**: GEN-01, GEN-02, GEN-06  
**Success Criteria** (what must be TRUE):

1.  Rebuilding `learning` on the generalized core gives the same item, segment, fact and FTS counts and the same citations as the copied-script build
2.  Rerunning a stage with unchanged inputs and version does no work; changing a stage version or input re-runs only the affected items
3.  Transcribe, diarize, label and embed run as DB-free kernels through a local executor and produce the same outputs as before
4.  A fact with numbers missing from its quote is rejected, a frame outside tolerance resolves to no frame, and re-transcribing an item marks its facts `stale`

**Plans**: TBD  
**Research**: Unlikely (SQLite migrations, stage ledger and executor patterns are established)

### Phase 6: Remote GPU and Queue

**Goal**: Any client machine (e.g. Note5) sends GPU-heavy jobs to the GPU host set in machine config (e.g. DCS4), which runs one heavy job at a time across corpora without colliding with GTM.  
**Depends on**: Phase 5  
**Requirements**: GEN-03, GEN-04  
**Success Criteria** (what must be TRUE):

1.  From a client machine, transcribe, label and embed jobs for a corpus it owns run on the configured GPU host, and results land only in the owner machine's corpus DB
2.  Submitting the same job twice yields one result and no duplicate GPU work
3.  Jobs from two corpora run one at a time on the GPU host, and jobs wait while a PAUSE flag or a foreign GPU job (e.g. GTM) is active
4.  Killing the worker mid-job or putting the client to sleep loses no work; resumed jobs finish with one result each

**Plans**: TBD  
**Research**: Likely (HTTP service vs SMB spool transport, interactive-session GPU worker on Windows, LAN firewall, GPU guard against GTM jobs)

### Phase 7: Connectors and Portability

**Goal**: Sources plug in through one generic read-only connector contract chosen per source in corpus config, and KAS runs on another machine with only machine config changed.  
**Depends on**: Phase 6  
**Requirements**: GEN-05, GEN-07  
**Success Criteria** (what must be TRUE):

1.  The Curseduca connector runs through the generic contract (credentials, scope allowlist, raw staging, pacing, auth-expiry stop, download gates, item states), selected in `corpora/learning.yaml`, and a `learning` fetch rerun changes nothing
2.  A connector write call is a guard failure under the contract
3.  On a second machine, KAS installs, `kas doctor` passes, and the user can search a corpus there with only `~/.kas/config.yaml` changed (no code or corpus-file edits)

**Plans**: TBD  
**Research**: Unlikely (contract shape comes from the working Curseduca connector)

## Progress

**Execution Order:**  
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7

| Phase | Plans Complete | Status | Completed |
| --- | --- | --- | --- |
| 1\. Bootstrap on DCS4 | 0/TBD | Not started | \- |
| 2\. First Slice End to End | 0/TBD | Not started | \- |
| 3\. Labels, Search and Access | 0/TBD | Not started | \- |
| 4\. Full First Corpus | 0/TBD | Not started | \- |
| 5\. Core Generalization | 0/TBD | Not started | \- |
| 6\. Remote GPU and Queue | 0/TBD | Not started | \- |
| 7\. Connectors and Portability | 0/TBD | Not started | \- |