# Subagent: gsd-project-researcher — Features research

- Session: [Note5 project location](<2026-11-28-17-57-26---00-Note5-project-location.md>)
- Agent: `a57068406defdff40`
- Model: sonnet
- Mode: background
- Start: 2026-11-28T21:18:06.571Z
- End: 2026-11-28T21:20:08.786Z

---

## 🧑 User — 2026-11-28 18:18

> <research_type>
> Project Research — Features dimension for a local-first knowledge assimilation engine that turns sources (course videos first, later mail/files/ERPs) into a searchable, labeled, citable corpus exposed via CLI + MCP to other AI-assisted projects.
> </research_type>
>
> <milestone_context>
> Greenfield: What features do personal/team knowledge-ingestion and media-to-knowledge (video course → transcript + frames + extracted facts + search) systems have? What's table stakes vs differentiating? v1 target: Smart Academy course (Curseduca platform) fully assimilated into a `learning` corpus with cited facts (`@mm:ss`, frames) queryable via MCP.
> </milestone_context>
>
> <question>
> What features do these products have? What's table stakes vs differentiating?
> </question>
>
> <required_reading>
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md (Project context)
> - C:/Projects/KAS-Knowledge-Assimilation/PLAN.md (detailed seed plan)
> </required_reading>
>
> <downstream_consumer>
> Your FEATURES.md feeds into requirements definition. Categorize clearly:
> - Table stakes (must have or users leave)
> - Differentiators (competitive advantage)
> - Anti-features (things to deliberately NOT build)
> </downstream_consumer>
>
> <quality_gate>
> - [ ] Categories are clear (table stakes vs differentiators vs anti-features)
> - [ ] Complexity noted for each feature
> - [ ] Dependencies between features identified
> </quality_gate>
>
> <output>
> Write to: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/FEATURES.md
> Use template: C:/Users/Wolf/.claude/gsd-core/templates/research-project/FEATURES.md
> English only. Do not commit.
> </output>


**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/PLAN.md"
}
```

**Tool: Read**

```
{
 "file_path": "C:/Users/Wolf/.claude/gsd-core/templates/research-project/FEATURES.md"
}
```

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
1	# KAS — Knowledge Assimilation: project plan
2	
3	2026-11-28 · v01 · seed plan for a new project (start with `/gsd-new-project` and this file as input)
4	
5	## 1\. Purpose
6	
7	One engine that turns any source (file stores, mailboxes, ERPs, ad platforms, course platforms, recordings) into a searchable, labeled, citable corpus. Every project (GTM, CIM, APEX, others) consumes a corpus instead of building its own ingestion.
8	
9	**Goals**
10	
11	*   Assimilate once, reuse everywhere: no duplicated ingestion, transcription or labeling code across projects.
12	*   Separate corpora per domain (company data never mixes with personal data), shared code and tooling.
13	*   Every fact is citable back to its source (file, message, or video `@mm:ss` / frame).
14	*   Idempotent, resumable, unattended runs on DCS4 (RTX 4090).
15	
16	**Non-goals (v1)**
17	
18	*   No UI beyond CLI + MCP read access.
19	*   No rewrite of GTM's working code: extract and generalize it.
20	*   No cloud processing by default (local GPU first; paid APIs only after a preflight and a cost cap).
21	
22	## 2\. Origin: what GTM already proved (DCS4, `D:\Projects\GTM-Strategy-Execution`)
23	
24	| Area | Proven in GTM | Reuse |
25	| --- | --- | --- |
26	| Assimilation standard | 8 stages: connect → stage raw → records → files → repo → noise → report/verify → facts (`ARCHITECTURE.md`) | Becomes the KAS core contract |
27	| Registry and runs | `source_system` row per (system, company); `runs` row with heartbeat; cursor for incremental reruns (`tools/index/assimilate.py`) | Core |
28	| Repo | SHA-256 blob store, dedup against everything held, verify pass (`tools/index/repo.py`, `C:\InfonovaRepo`) | Core |
29	| Audio | Mono 16 kHz Opus 32 kbit/s (~14 MB/h), SHA-256, duration via ffprobe (`tools/youtube/takeout_audio.py`) | Media module |
30	| Keyframes | ffmpeg keyframe-only decode, `scene > 0.12` + 1 frame / 5 min, max width 1280, `index.json` with timestamps written last as completion marker | Media module |
31
… [9037 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
1	# Features Research Template
2	
3	Template for `.planning/research/FEATURES.md` — feature landscape for the project domain.
4	
5	<template>
6	
7	`​``markdown
8	# Feature Research
9	
10	**Domain:** [domain type]
11	**Researched:** [date]
12	**Confidence:** [HIGH/MEDIUM/LOW]
13	
14	## Feature Landscape
15	
16	### Table Stakes (Users Expect These)
17	
18	Features users assume exist. Missing these = product feels incomplete.
19	
20	| Feature | Why Expected | Complexity | Notes |
21	|---------|--------------|------------|-------|
22	| [feature] | [user expectation] | LOW/MEDIUM/HIGH | [implementation notes] |
23	| [feature] | [user expectation] | LOW/MEDIUM/HIGH | [implementation notes] |
24	| [feature] | [user expectation] | LOW/MEDIUM/HIGH | [implementation notes] |
25	
26	### Differentiators (Competitive Advantage)
27	
28	Features that set the product apart. Not required, but valuable.
29	
30	| Feature | Value Proposition | Complexity | Notes |
31	|---------|-------------------|------------|-------|
32	| [feature] | [why it matters] | LOW/MEDIUM/HIGH | [implementation notes] |
33	| [feature] | [why it matters] | LOW/MEDIUM/HIGH | [implementation notes] |
34	| [feature] | [why it matters] | LOW/MEDIUM/HIGH | [implementation notes] |
35	
36	### Anti-Features (Commonly Requested, Often Problematic)
37	
38	Features that seem good but create problems.
39	
40	| Feature | Why Requested | Why Problematic | Alternative |
41	|---------|---------------|-----------------|-------------|
42	| [feature] | [surface appeal] | [actual problems] | [better approach] |
43	| [feature] | [surface appeal] | [actual problems] | [better approach] |
44	
45	## Feature Dependencies
46	
47	`​``
48	[Feature A]
49	    └──requires──> [Feature B]
50	                       └──requires──> [Feature C]
51	
52	[Feature D] ──enhances──> [Feature A]
53	
54	[Feature E] ──conflicts──> [Feature F]
55	`​``
56	
57	### Dependency Notes
58	
59	- **[Feature A] requires [Feature B]:** [why the dependency exists]
60	- 
… [2749 chars truncated]
```

</details>

**Tool: WebSearch**

```
{
 "query": "NotebookLM features source citations video sources timestamps audio overview 2026",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "video RAG pipeline transcript keyframes timestamp citations open source local-first",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "MCP server knowledge base search cite tools design best practices local-first personal knowledge",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "hybrid search BM25 plus embeddings reciprocal rank fusion SQLite FTS5 sqlite-vec reranking best practice",
 "mode": "standard"
}
```

<details><summary>Tool result</summary>

```
Web search results for query: "video RAG pipeline transcript keyframes timestamp citations open source local-first"

Links: [{"title":"visual rag for video search","url":"https://cloudinary.com/blog/visual-rag-for-video-search"},{"title":"cloudinary.com","url":"https://cloudinary.com/blog/?p=40661"},{"title":"pypi.org","url":"https://pypi.org/project/VidChain/"},{"title":"pypi.org","url":"https://pypi.org/project/videochain/"},{"title":"DEV Community","url":"https://dev.to/monesh_r_3c3998c70d766880/i-built-a-video-search-engine-that-actually-understands-whats-being-said-and-shown-try-it-and-3k3e"},{"title":"NEWVectors or files. Pick a path.Start →","url":"https://mixpeek.com/video-rag"},{"title":"github.com","url":"https://github.com/shrvan30/vidrag"},{"title":"Agentic AI / Generative AI","url":"https://developer.nvidia.com/blog/?p=93893"},{"title":"video query rs","url":"https://github.com/jo32/video-query-rs"},{"title":"DEV Community","url":"https://dev.to/chris_king_bcff3b9663e84a/i-open-sourced-videoanalyzer-turn-raw-video-into-structured-ai-context-4l9i"},{"title":"mini videorag","url":"https://pypi.org/project/mini-videorag/"},{"title":"pypi.org","url":"https://pypi.org/project/vidchain/0.6.0/"},{"title":"Making Video Content Searchable with Docling and OpenRAG","url":"https://sonicdmg.github.io/blog/video-to-openrag-searchable-transcripts"},{"title":"Blog | Developer | | 7 min read","url":"https://www.actian.com/blog/developer/searching-inside-training-videos-without-watching-them/"},{"title":"From Videos to Insight: RAG with Open LLMs","url":"https://badrinatarajan.substack.com/p/from-videos-to-insight-rag-with-open"},{"title":"Revolutionizing video search with multimodal AI","url":"https://kx.com/?p=11190"},{"title":"media search","url":"https://ikouchiha47.github.io/2025/10/02/media-search.html"},{"title":"Video RAG Pipeline","url":"https://www.mixpeek.com/recipes/video-rag-pipeline"},{"title":"video rag for long videos","url":"https://learnopencv.com/vide
… [1933 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "hybrid search BM25 plus embeddings reciprocal rank fusion SQLite FTS5 sqlite-vec reranking best practice"

Links: [{"title":"DEV Community","url":"https://dev.to/soytuber/building-a-hybrid-rag-in-200-lines-sqlite-fts5-sqlite-vec-rrf-38h1"},{"title":"SQLite is Enough. Lexical, Semantic, and Hybrid Search with scrydb","url":"https://arxiv.org/pdf/2608.24060"},{"title":"semantic-memory 0.5.0","url":"https://docs.rs/crate/semantic-memory/0.5.0/source/src/search.rs"},{"title":"docs.rs","url":"https://docs.rs/semantic-memory/0.3.0/src/semantic_memory/search.rs.html"},{"title":"Simon Willison’s Weblog","url":"https://feeds.simonwillison.net/2024/Oct/4/hybrid-full-text-search-and-vector-search-with-sqlite"},{"title":"Simon Willison’s Weblog","url":"https://simonwillison.net/2024/Oct/4/hybrid-full-text-search-and-vector-search-with-sqlite/"},{"title":"github.com%2Fliamca%2Fsqlite hybrid search","url":"https://awesome.ecosyste.ms/projects/github.com%2Fliamca%2Fsqlite-hybrid-search"},{"title":"Hybird search with SQLite AI and SQLite Vector","url":"https://pypi.org/project/sqlite-rag/"},{"title":"Simon Willison’s Weblog","url":"https://simonwillison.net/2024/Oct/4"},{"title":"sqlrite-engine 0.5.0","url":"https://docs.rs/crate/sqlrite-engine/0.5.0/source/docs/fts.md"}]

The results point to a common pattern: run BM25 (FTS5) and vector search (sqlite-vec) side by side, then fuse the ranked lists with RRF. The sources are mostly blog posts and project READMEs, so treat the specifics as practitioner guidance rather than settled benchmarks.

- **Core pattern:** One write-up describes running both queries in parallel and fusing them with RRF, with each document scored by summing 1/(k + rank) across methods. Two queries run in parallel — one against FTS5, one against the vector index — and we fuse their rankings using Reciprocal Rank Fusion.
- **Why fusion works:** The same write-up argues that a more complicated reranker often fails to beat simple fusio
… [1645 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "MCP server knowledge base search cite tools design best practices local-first personal knowledge"

Links: [{"title":"# Knowledge Base MCP Server","url":"https://cdn.jsdelivr.net/gh/jeanibarz/knowledge-base-mcp-server@main/README.md"},{"title":"# @teknologika/mcp-local-knowledge","url":"https://cdn.jsdelivr.net/npm/@teknologika/mcp-local-knowledge@0.1.4/README.md"},{"title":"glama.ai","url":"https://glama.ai/mcp/servers/oz3ybr6gta"},{"title":"MCP server exposing a local markdown knowledge base","url":"https://pypi.org/project/mcp-kb/0.3.0/"},{"title":"MCP server exposing a local markdown knowledge base","url":"https://pypi.org/project/mcp-kb/0.2.0/"},{"title":"perlahm0404 researchagent","url":"https://lobehub.com/mcp/perlahm0404-researchagent"},{"title":"glama.ai","url":"https://glama.ai/mcp/servers/IvenKooLab/loci"},{"title":"MCP server exposing a local markdown knowledge base","url":"https://pypi.org/project/mcp-kb/0.3.5/"},{"title":"MCP server exposing a local markdown knowledge base","url":"https://pypi.org/project/mcp-kb/0.3.4/"},{"title":"mcp kb","url":"https://pypi.org/project/mcp-kb/"},{"title":"kb mcp","url":"https://glama.ai/mcp/servers/AniJP/kb-mcp"},{"title":"Keyboard shortcuts","url":"https://ttdonovan.github.io/kb-mcp/print.html"},{"title":"一个本地优先的知识库,支持语义(向量)搜索和关键词(FTS5)搜索,通过 MCP 暴露。需要一个本地 SQLite 数据库文件进行存储,可以通过环境变量 KB_DB_PATH 进行配置。","url":"https://lobehub.com/zh/mcp/handrew-knowledge-base-mcp"},{"title":"xknow mcp","url":"https://glama.ai/mcp/servers/techreone/xknow-mcp"},{"title":"glama.ai","url":"https://glama.ai/mcp/servers/a1eujzebis"},{"title":"handrew knowledge base mcp","url":"https://lobehub.com/ja/mcp/handrew-knowledge-base-mcp"},{"title":"cwente25 knowledgebasemcp","url":"https://lobehub.com/nl/mcp/cwente25-knowledgebasemcp"},{"title":"# LocalKB - Local Knowledge Base MCP Server","url":"https://glama.ai/mcp/servers/@yuzuponikemi/localsearch-mcp/blob/9a54f0daae78a0d2052353be5809f33bb62f220c/README.md"},{"title":"
… [2208 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "NotebookLM features source citations video sources timestamps audio overview 2026"

Links: [{"title":"What Is NotebookLM? Features and How to Use It in 2026","url":"https://www.digitalocean.com/resources/articles/what-is-notebooklm"},{"title":"Notetaking using laptop and analog notebook","url":"https://techcrunch.com/2024/09/26/googles-notebooklm-enhances-ai-note-taking-with-youtube-audio-file-sources-sharable-audio-discussions"},{"title":"what is notebooklm article","url":"https://www.simplilearn.com/what-is-notebooklm-article"},{"title":"I didn’t know NotebookLM could do this — 10 features hiding in plain sight","url":"https://www.tomsguide.com/ai/i-didnt-know-notebooklm-could-do-this-10-features-hiding-in-plain-sight"},{"title":"The AI Know-It-All: Why NotebookLM Is the Best Tool for School, Work and Play","url":"https://www.aol.com/googles-notebooklm-ai-sense-information-200011071.html"},{"title":"What Is NotebookLM? A Guide","url":"https://beginnersinai.org/?p=30961"},{"title":"Quick Answer","url":"https://techpp.com/2025/07/15/best-notebooklm-features/"},{"title":"NotebookLM Quide for AI.Edge Users 2025","url":"https://www.adventuresincre.com/wp-content/uploads/2025/07/NotebookLM-Quide-for-AI.Edge-Users-2025.pdf"},{"title":"How to Use NotebookLM: 12 Steps, 75 Min [2026]","url":"https://tech-insider.org/au/?p=1167"},{"title":"neuroanalytics.github.io","url":"https://neuroanalytics.github.io/neuroanalytics-datasets/notebooklm"},{"title":"Generative AI","url":"https://aiweekly.co/learning-ai/generative-ai/how-to-use-notebooklm"},{"title":"Notebook LM Tutorial: Sources, Notes, Mind Maps & Audio (Full Transcript)","url":"https://gotranscript.com/public/notebook-lm-tutorial-sources-notes-mind-maps-audio"},{"title":"NotebookLM is getting a big upgrade — here’s what you can do with video overviews and smart sharing","url":"https://tomsguide.com/ai/forget-chatgpt-heres-why-notebooklm-is-better-for-team-projects"},{"title":"NotebookLM Guid
… [2145 chars truncated]
```

</details>

**Tool: Write**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/FEATURES.md",
 "content": "# Feature Research\n\n**Domain:** Local-first knowledge assimilation engine (sources -> searchable, labeled, citable corpus) exposed via CLI + MCP; first source = video course (Curseduca / Smart Academy)\n**Researched:** 2026-11-28\n**Confidence:** MEDIUM (project docs and GTM-proven pipeline are HIGH; competitor/market claims come from blog and README-grade web sources, MEDIUM-LOW, and are used only to calibrate expectations)\n\n## Framing\n\nKAS is not a consumer product. Its \"users\" are (1) the owner running assimilation unattended and (2) AI-assisted projects (CIM first) that call `search`/`cite`/`facts`/`lesson` over MCP. \"Table stakes\" therefore means: what a downstream agent or the owner will treat as broken if missing. The differentiator is already stated in Core Value: **every fact citable to its exact source span, and reruns never duplicate or lose work.** Most of the market (NotebookLM, RAG-over-folder MCP servers, meeting-note tools) stops at chunk-level citation; KAS goes to fact-level, frame-level citation with verification.\n\n## Feature Landscape\n\n### Table Stakes (Users Expect These)\n\nMissing any of these = the corpus cannot be trusted or consumed.\n\n| Feature | Why Expected | Complexity | Notes |\n|---------|--------------|------------|-------|\n| Idempotent, resumable ingestion (cursor, per-item completion markers, atomic `.tmp` -> replace writes, 
… [23689 chars truncated]
```

<details><summary>Tool result</summary>

```
File created successfully at: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/FEATURES.md (file state is current in your context — no need to Read it back)
```

</details>

**Tool: SubagentHandback**

```
{
 "message": "## RESEARCH COMPLETE (Features dimension)\n\n**File written:** C:/Projects/KAS-Knowledge-Assimilation/.planning/research/FEATURES.md (not committed)\n**Confidence:** MEDIUM. Project and GTM-derived facts are HIGH. Competitor and market claims come from web sources of README or blog quality, so they are MEDIUM-LOW. I used them only to calibrate expectations. I skipped the research-plan and cache seam because the questions were few and the search tool was enough.\n\n### Key findings\n- **Differentiator:** the market stops at chunk-level citation. NotebookLM-class tools, KB-over-MCP servers and video-RAG projects all do this. KAS can differentiate on fact-level citation (`@mm:ss` plus frame) with a grounding check, plus idempotent rebuildable derived state. Nothing I surveyed combines platform connectors, timestamp and frame-level fact citation, and a read-only MCP.\n- **Table stakes:** idempotent and resumable runs, registry and provenance, SHA-256 blob dedup with verify, disk preflight, polite connector with clean 401 stop, ASR with word timestamps and auto-detect, a persisted timestamped segment store, keyframes, `lesson.md`, Portuguese-safe FTS5, hybrid FTS5 plus bge-m3 fused with RRF, one shared citation schema on every result, a narrow read-only MCP surface (`search`, `cite`, `facts`, `lesson`, plus `outline` and `status`), schema-validated labels, registry-vs-courses-page reconciliation, and a single-job GPU queue before the full-course run.\n- **Cheap diff
… [2214 chars truncated]
```

<details><summary>Tool result</summary>

```
{"success":true,"message":"Report delivered to your caller."}
```

</details>
