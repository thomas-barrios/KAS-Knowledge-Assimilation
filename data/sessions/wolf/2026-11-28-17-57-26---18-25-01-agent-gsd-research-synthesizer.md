# Subagent: gsd-research-synthesizer — Synthesize research

- Session: [Note5 project location](<2026-11-28-17-57-26---00-Note5-project-location.md>)
- Agent: `a45bd2f0791669b9e`
- Model: haiku
- Mode: background
- Start: 2026-11-28T21:25:01.286Z
- End: 2026-11-28T21:27:14.624Z

---

## 🧑 User — 2026-11-28 18:25

> <task>
> Synthesize research outputs into SUMMARY.md.
> </task>
>
> <required_reading>
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/research/STACK.md
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/research/FEATURES.md
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/research/ARCHITECTURE.md
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/research/PITFALLS.md
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md (context)
> </required_reading>
>
> <notes>
> - Known conflict to resolve explicitly: ARCHITECTURE.md recommends an SMB file spool on DCS4 for remote GPU jobs; STACK.md recommends a small FastAPI "gpud" HTTP job service on DCS4 (SMB/SSH as fallback). Both agree: Note5 is sole writer of kas.db, jobs content-addressed/idempotent, only audio crosses the LAN, one resident worker on DCS4. Recommend one for v1 (with the other behind the same Executor interface) and flag the spike that decides it.
> - All three of Architecture, Pitfalls and Stack recommend pulling minimal remote GPU dispatch into Phase 2 (Note5 has no GPU). Reflect that in roadmap implications.
> - Stress cross-cutting citation decisions (segment IDs, quote, t_end, ms timestamps) that must land before the label schema.
> - English only.
> </notes>
>
> <output>
> Write to: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/SUMMARY.md
> Use template: C:/Users/Wolf/.claude/gsd-core/templates/research-project/SUMMARY.md
> Commit after writing (all files in .planning/research/) with: node C:/Users/Wolf/.claude/gsd-core/bin/gsd-tools.cjs query commit "docs: complete project research" --files .planning/research/  (run from C:/Projects/KAS-Knowledge-Assimilation)
> </output>


**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/STACK.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/FEATURES.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/ARCHITECTURE.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/PITFALLS.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Users/Wolf/.claude/gsd-core/templates/research-project/SUMMARY.md"
}
```

<details><summary>Tool result</summary>

```
1	# Stack Research
2	
3	**Domain:** Local-first knowledge assimilation engine (Python CLI + MCP server, SQLite/FTS5 corpus, media pipeline, remote GPU jobs Note5 -> DCS4, both Windows 11)
4	**Researched:** 2026-11-28
5	**Overall confidence:** MEDIUM-HIGH (versions verified against the PyPI registry on 2026-11-28; architecture choices are reasoned from verified facts; items marked LOW or "spike" need a hands-on check before the phase that depends on them)
6	
7	Confidence legend: HIGH = version/fact read from PyPI API or official docs/changelog; MEDIUM = official docs partly read or reasoned from verified facts; LOW = single web source or training-data memory, verify in a spike.
8	
9	## Headline Decisions
10	
11	1. **Packaging:** `uv` + `pyproject.toml` + `hatchling`, src layout, one distribution `kas` with extras (`gpu`, `dev`). Note5 installs the light base (no torch). DCS4 installs `kas[gpu]`.
12	2. **CLI:** Typer 0.29.x. Layered config (flag > env > `~/.kas/config.yaml` > default) is done by **pydantic-settings**, not by the CLI framework.
13	3. **MCP:** official `mcp` SDK **2.x** (`MCPServer`), stdio transport, read-only tools. Do not use `FastMCP` 4 unless a need for middleware/composition appears.
14	4. **HTTP client:** `httpx2` (Pydantic's maintained continuation of httpx), because the MCP SDK 2.x already depends on it.
15	5. **Remote GPU:** a small **HTTP job service ("gpud") on DCS4** (FastAPI + uvicorn, bearer token, local SQLite queue, single worker, content-addressed audio upload), started as a **Scheduled Task in the interactive user session**. Not SSH, not a broker-based queue (Celery/RQ/Dramatiq/Huey).
16	6. **GPU libraries:** keep GTM's proven set (faster-whisper large-v3, pyannote community-1, Ollama qwen3:14b + bge-m3). **Freeze GTM's DCS4 environment first and use it as the baseline pin set**; do not chase latest torch.
17	7. **Search:** SQLite FTS5 (unicode61, remove_diacritics) + float32 embeddings in SQLite BLOBs searched with numpy; fuse with R
… [26868 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
1	# Feature Research
2	
3	**Domain:** Local-first knowledge assimilation engine (sources -> searchable, labeled, citable corpus) exposed via CLI + MCP; first source = video course (Curseduca / Smart Academy)
4	**Researched:** 2026-11-28
5	**Confidence:** MEDIUM (project docs and GTM-proven pipeline are HIGH; competitor/market claims come from blog and README-grade web sources, MEDIUM-LOW, and are used only to calibrate expectations)
6	
7	## Framing
8	
9	KAS is not a consumer product. Its "users" are (1) the owner running assimilation unattended and (2) AI-assisted projects (CIM first) that call `search`/`cite`/`facts`/`lesson` over MCP. "Table stakes" therefore means: what a downstream agent or the owner will treat as broken if missing. The differentiator is already stated in Core Value: **every fact citable to its exact source span, and reruns never duplicate or lose work.** Most of the market (NotebookLM, RAG-over-folder MCP servers, meeting-note tools) stops at chunk-level citation; KAS goes to fact-level, frame-level citation with verification.
10	
11	## Feature Landscape
12	
13	### Table Stakes (Users Expect These)
14	
15	Missing any of these = the corpus cannot be trusted or consumed.
16	
17	| Feature | Why Expected | Complexity | Notes |
18	|---------|--------------|------------|-------|
19	| Idempotent, resumable ingestion (cursor, per-item completion markers, atomic `.tmp` -> replace writes, lock files) | Long unattended runs (~30 h audio, 40-50 GB) will be interrupted; reruns must not duplicate or lose work (Core Value) | MEDIUM | Extract from GTM `assimilate.py`. Completion marker pattern (e.g. `index.json` written last) is the proven mechanism. |
20	| Source registry + runs with heartbeat | Need to know what was ingested, from where, when, and whether a run is alive | LOW | `source_system` + `runs` tables; generalize from GTM. |
21	| Provenance on every item/derived artifact | Citations are meaningless without a stable chain item -> source URL/lesson id 
… [23635 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
1	# Architecture Research
2	
3	**Domain:** Local-first knowledge assimilation engine (connectors -> staged raw -> records -> content-addressed blob repo -> media processing -> labeling -> embeddings -> CLI/MCP), one SQLite DB + blob repo per corpus, orchestrated from a GPU-less laptop (Note5) with GPU stages executed on a remote RTX 4090 (DCS4)
4	**Researched:** 2026-11-28
5	**Confidence:** MEDIUM-HIGH. HIGH on the SQLite single-writer rule (official docs) and on the stage/ledger/CAS patterns (long-established practice, proven in GTM). MEDIUM on the remote spool protocol details (designed here from standard patterns; Windows/SMB behaviour needs a spike). LOW on Python 3.13 wheel availability for the GPU stack on DCS4 (not verified; see Open Questions).
6	
7	## Standard Architecture
8	
9	Systems of this kind (ETL-for-knowledge, "personal data lake", RAG ingestion pipelines) converge on the same shape: **pluggable connectors feed an idempotent, ledger-driven stage pipeline; everything lands in a content-addressed store plus one relational index; heavy compute is isolated behind a job boundary; reads go through a thin access layer.** KAS's 8-stage GTM standard already is this shape. The new architectural problem KAS adds is that the **data lives on the client (Note5) while the GPU lives elsewhere (DCS4)**. The recommendation below resolves that with one hard rule:
10	
11	> **Single-writer rule:** `kas.db` and the blob repo are only ever opened by processes running on the machine that owns the corpus. The GPU machine never touches them. GPU work crosses the machine boundary only as small, content-addressed *job bundles* (inputs out, results back), and results are ingested by the owner machine in its own transaction.
12	
13	SQLite's own docs state that a database on a network filesystem is "at the user's risk" and can corrupt; WAL needs shared memory and so requires all connections on the same host. That makes "DCS4 mounts the corpus and writes to the DB" a non-starter, 
… [45895 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
1	# KAS — Knowledge Assimilation
2	
3	## What This Is
4	
5	One engine that turns any source (file stores, mailboxes, ERPs, ad platforms, course platforms, recordings) into a searchable, labeled, citable corpus. Every project (GTM, CIM, APEX, others) consumes a corpus through CLI/MCP instead of building its own ingestion. Built for the user's own projects; first new source is the Smart Academy course (Curseduca white-label), feeding the CIM project.
6	
7	## Core Value
8	
9	Every fact is citable back to its exact source — file, message, or video `@mm:ss` / frame — and assimilation runs idempotently, so reruns never duplicate or lose work.
10	
11	## Requirements
12	
13	### Validated
14	
15	(None yet — ship to validate. GTM proved the approach on DCS4; see Context.)
16	
17	### Active
18	
19	- [ ] Scaffold: repo, `CLAUDE.md`, `ARCHITECTURE.md`, `corpora/*.yaml` format, Python env; `kas --help` runs on Note5
20	- [ ] Per-machine configuration: corpus root (`--corpus-root` > `KAS_CORPUS_ROOT` > `~/.kas/config.yaml` > default `C:\KAS`), per-corpus root override, secrets dir (`--secrets-dir` > `KAS_SECRETS_DIR` > machine config > `~/.kas/secrets`)
21	- [ ] Core: registry (`source_system`), runs with heartbeat and cursor, SHA-256 blob repo with dedup and verify, items/content/FTS5, noise rules — generalized from GTM
22	- [ ] Media: Opus audio, keyframes with `index.json`, faster-whisper large-v3 transcription (language auto-detect), pyannote diarization, registration as items
23	- [ ] Remote GPU execution: Note5 submits GPU-heavy jobs (transcribe, diarize, label, embed) to DCS4 (RTX 4090) and receives results; one heavy GPU job at a time via a queue
24	- [ ] Curseduca connector: reuse logged-in browser session, lesson tree, watch + video metadata, video download with size check, only courses shown on the user's courses page
25	- [ ] `lesson.md` per lesson: transcript with frames inline at their timestamps
26	- [ ] Label engine with per-corpus schemas; `course-auction` schema 
… [5306 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
1	# Research Summary Template
2	
3	Template for `.planning/research/SUMMARY.md` — executive summary of project research with roadmap implications.
4	
5	<template>
6	
7	`​``markdown
8	# Project Research Summary
9	
10	**Project:** [name from PROJECT.md]
11	**Domain:** [inferred domain type]
12	**Researched:** [date]
13	**Confidence:** [HIGH/MEDIUM/LOW]
14	
15	## Executive Summary
16	
17	[2-3 paragraph overview of research findings]
18	
19	- What type of product this is and how experts build it
20	- The recommended approach based on research
21	- Key risks and how to mitigate them
22	
23	## Key Findings
24	
25	### Recommended Stack
26	
27	[Summary from STACK.md — 1-2 paragraphs]
28	
29	**Core technologies:**
30	- [Technology]: [purpose] — [why recommended]
31	- [Technology]: [purpose] — [why recommended]
32	- [Technology]: [purpose] — [why recommended]
33	
34	### Expected Features
35	
36	[Summary from FEATURES.md]
37	
38	**Must have (table stakes):**
39	- [Feature] — users expect this
40	- [Feature] — users expect this
41	
42	**Should have (competitive):**
43	- [Feature] — differentiator
44	- [Feature] — differentiator
45	
46	**Defer (v2+):**
47	- [Feature] — not essential for launch
48	
49	### Architecture Approach
50	
51	[Summary from ARCHITECTURE.md — 1 paragraph]
52	
53	**Major components:**
54	1. [Component] — [responsibility]
55	2. [Component] — [responsibility]
56	3. [Component] — [responsibility]
57	
58	### Critical Pitfalls
59	
60	[Top 3-5 from PITFALLS.md]
61	
62	1. **[Pitfall]** — [how to avoid]
63	2. **[Pitfall]** — [how to avoid]
64	3. **[Pitfall]** — [how to avoid]
65	
66	## Implications for Roadmap
67	
68	Based on research, suggested phase structure:
69	
70	### Phase 1: [Name]
71	**Rationale:** [why this comes first based on research]
72	**Delivers:** [what this phase produces]
73	**Addresses:** [features from FEATURES.md]
74	**Avoids:** [pitfall from PITFALLS.md]
75	
76	### Phase 2: [Name]
77	**Rationale:** [why this order]
78	**Delivers:** [what this ph
… [2929 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
1	# Pitfalls Research
2	
3	**Domain:** Local-first knowledge assimilation engine: course-platform video ingestion (Curseduca / Bunny Stream HLS, browser-session reuse) -> faster-whisper large-v3 (PT/EN) -> pyannote diarization -> LLM fact extraction with timestamp citations -> bge-m3 + SQLite FTS5 -> CLI/MCP; GPU work dispatched from a GPU-less Windows laptop (Note5) to a Windows RTX 4090 box (DCS4)
4	**Researched:** 2026-11-28
5	**Confidence:** MEDIUM overall. Findings tagged `[GTM]` are proven in the project's own history (PLAN.md section 2). Findings tagged `[WEB]` were cross-checked by web search only (tier MEDIUM at best, per the confidence seam). Findings tagged `[EXP]` come from domain experience and are marked "verify in phase" where cheap to test. Nothing here was verified against live Curseduca endpoints.
6	
7	Phase numbers follow PLAN.md section 6 (0 Scaffold, 1 Core, 2 Media, 3 Curseduca, 4 Label+search+access, 5 GPU queue, 6 Full course).
8	
9	---
10	
11	## Roadmap-Level Findings (read first)
12	
13	Three things in the current phase plan are themselves pitfalls:
14	
15	1. **Phase 2 cannot be verified without remote GPU, but the GPU queue is Phase 5.** Note5 has no GPU, and Phase 2's "done when" (a local MP4 -> transcript + FTS hit) needs faster-whisper on DCS4. Phases 2-4 will therefore be driven by ad-hoc ssh/copy, which is exactly how KAS collides with GTM's live GPU runs on DCS4. Pull a **minimal dispatch + lock** (job spec, inbox/outbox, one-at-a-time guard, foreign-GPU-process check) into Phase 2; Phase 5 then generalizes it for multiple corpora.
16	2. **Citation integrity is the Core Value but is only addressed in Phase 4.** Citation drift is decided by decisions made in Phases 2-3 (timestamp units, segment IDs, transcript versioning, audio/video offset). Make "segment-addressable transcripts + versioned stage outputs" a Phase 1/2 exit criterion, and add a citation verifier in Phase 4 that is a hard gate, not a report.
17	3. **The critical path of
… [56902 chars truncated]
```

</details>

**Tool: Write**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/SUMMARY.md",
 "content": "# Project Research Summary\n\n**Project:** KAS (Knowledge Assimilation)\n**Domain:** Local-first knowledge assimilation engine: course-video connector -> media pipeline -> labeled, citable SQLite/FTS5 corpus, exposed via CLI + read-only MCP; GPU work offloaded from Note5 (Windows laptop, no GPU) to DCS4 (Windows, RTX 4090)\n**Researched:** 2026-11-28\n**Confidence:** MEDIUM overall (stack versions verified on PyPI; architecture and pitfalls are reasoned from verified GTM history plus web/experience sources; several items need spikes)\n\n## Executive Summary\n\nKAS is a single-owner, local-first ingestion engine, not a product. Its value is that every extracted fact is citable to an exact source span (`@mm:ss` plus frame) and that reruns never duplicate or lose work. Experts building this shape use: pluggable read-only connectors that stage raw data first, an idempotent ledger-driven stage pipeline, a content-addressed blob store plus one relational index per corpus, compute isolated behind a job boundary, and a thin read-only access layer. Research strongly supports this shape and the GTM-proven rules (large-v3 with language auto-detect, SHA-256 dedup, `.tmp` -> replace writes, marker-last completion, one heavy GPU job at a time).\n\nThe recommended stack is Python 3.13 on Note5 with `uv`, Typer, pydantic/pydantic-settings, the official `mcp` 2.x SDK (`MCPServer`, stdio, read-
… [37758 chars truncated]
```

<details><summary>Tool result (error)</summary>

```
<tool_use_error>Subagents should return findings as text, not write report files. Include this content in your final response instead.</tool_use_error>
```

</details>

**Tool: Bash**

```
{
 "command": "cd C:/Projects/KAS-Knowledge-Assimilation && node C:/Users/Wolf/.claude/gsd-core/bin/gsd-tools.cjs query commit \"docs: complete project research\" --files .planning/research/",
 "description": "Commit research files via gsd-tools"
}
```

<details><summary>Tool result</summary>

```
{
  "committed": true,
  "hash": "6293f6a",
  "reason": "committed"
}
```

</details>

**Tool: SubagentHandback**

```
{
 "message": "## SYNTHESIS COMPLETE (SUMMARY.md not persisted to disk)\n\n**Files synthesized:** STACK.md, FEATURES.md, ARCHITECTURE.md, PITFALLS.md (all in C:/Projects/KAS-Knowledge-Assimilation/.planning/research/), plus PROJECT.md for context.\n\n**Output:** Intended path C:/Projects/KAS-Knowledge-Assimilation/.planning/research/SUMMARY.md. The runtime refused the Write call for this filename (\"Subagents should return findings as text, not write report files\"). Per the refusal rule I did not retry or rename it. The four research files were committed (commit 6293f6a, \"docs: complete project research\"). The full SUMMARY.md follows so the orchestrator can persist it.\n\n**Roadmap at a glance:** Phase 0 scaffold/config; Phase 1 core data model and citation contract; Phase 2 media plus minimal remote GPU dispatch (pulled forward from Phase 5); Phase 3 Curseduca connector (parallel with late Phase 2); Phase 4 label/search/access; Phase 5 GPU queue hardening; Phase 6 full course and verification.\n\n**Confidence:** Overall MEDIUM. Gaps: DCS4 baseline env, interactive-session worker, HTTP vs SMB transport, httpx2/MCP 2.x API parity, Curseduca token lifetime.\n\n### SUMMARY.md (returned inline — runtime refused the write)\n\n# Project Research Summary\n\n**Project:** KAS (Knowledge Assimilation)\n**Domain:** Local-first knowledge assimilation engine: course-video connector -> media pipeline -> labeled, citable SQLite/FTS5 corpus, exposed via CLI + read-only MCP; GPU work offlo
… [23907 chars truncated]
```

<details><summary>Tool result</summary>

```
{"success":true,"message":"Report delivered to your caller."}
```

</details>
