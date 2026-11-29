# Subagent: gsd-project-researcher — Architecture research

- Session: [Note5 project location](<2026-11-28-17-57-26---00-Note5-project-location.md>)
- Agent: `aefaec2aa8b4e55d9`
- Model: sonnet
- Mode: background
- Start: 2026-11-28T21:18:06.618Z
- End: 2026-11-28T21:22:47.833Z

---

## 🧑 User — 2026-11-28 18:18

> <research_type>
> Project Research — Architecture dimension for a local-first knowledge assimilation engine (connectors → staged raw → records → SHA-256 blob repo → media processing → labeling → embeddings → CLI/MCP access), one SQLite DB + blob repo per corpus, code and data on a GPU-less Windows laptop (Note5) with GPU jobs executed remotely on a Windows RTX 4090 machine (DCS4).
> </research_type>
>
> <milestone_context>
> Greenfield: How are these systems typically structured? What are the major components? Pay special attention to: (1) remote GPU job dispatch when data lives on the client machine (file transfer vs shared folder, job queue, idempotency, result return); (2) per-machine config layering; (3) resumable, idempotent pipeline stages with run/cursor tracking.
> </milestone_context>
>
> <question>
> How are these systems typically structured? What are the major components?
> </question>
>
> <required_reading>
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md (Project context)
> - C:/Projects/KAS-Knowledge-Assimilation/PLAN.md (detailed seed plan, esp. §2–3)
> </required_reading>
>
> <downstream_consumer>
> Your ARCHITECTURE.md informs phase structure in roadmap. Include:
> - Component boundaries (what talks to what)
> - Data flow (how information moves)
> - Suggested build order (dependencies between components)
> </downstream_consumer>
>
> <quality_gate>
> - [ ] Components clearly defined with boundaries
> - [ ] Data flow direction explicit
> - [ ] Build order implications noted
> </quality_gate>
>
> <output>
> Write to: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/ARCHITECTURE.md
> Use template: C:/Users/Wolf/.claude/gsd-core/templates/research-project/ARCHITECTURE.md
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
 "file_path": "C:/Users/Wolf/.claude/gsd-core/templates/research-project/ARCHITECTURE.md"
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
1	# Architecture Research Template
2	
3	Template for `.planning/research/ARCHITECTURE.md` — system structure patterns for the project domain.
4	
5	<template>
6	
7	`​``markdown
8	# Architecture Research
9	
10	**Domain:** [domain type]
11	**Researched:** [date]
12	**Confidence:** [HIGH/MEDIUM/LOW]
13	
14	## Standard Architecture
15	
16	### System Overview
17	
18	`​``
19	┌─────────────────────────────────────────────────────────────┐
20	│                        [Layer Name]                          │
21	├─────────────────────────────────────────────────────────────┤
22	│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐        │
23	│  │ [Comp]  │  │ [Comp]  │  │ [Comp]  │  │ [Comp]  │        │
24	│  └────┬────┘  └────┬────┘  └────┬────┘  └────┬────┘        │
25	│       │            │            │            │              │
26	├───────┴────────────┴────────────┴────────────┴──────────────┤
27	│                        [Layer Name]                          │
28	├─────────────────────────────────────────────────────────────┤
29	│  ┌─────────────────────────────────────────────────────┐    │
30	│  │                    [Component]                       │    │
31	│  └─────────────────────────────────────────────────────┘    │
32	├─────────────────────────────────────────────────────────────┤
33	│                        [Layer Name]                          │
34	│  ┌──────────┐  ┌──────────┐  ┌──────────┐                   │
35	│  │ [Store]  │  │ [Store]  │  │ [Store]  │                   │
36	│  └──────────┘  └──────────┘  └──────────┘                   │
37	└─────────────────────────────────────────────────────────────┘
38	`​``
39	
40	### Component Responsibilities
41	
42	| Component | Responsibility | Typical Implementation |
43	|-----------|----------------|------------------------|
44	| [name] | [what it owns] | [how it's usually built] |
45	| [name] | [what it owns] | [how it's usually built] |
46	| [name] | [what it owns] | [how it's usually built] |
47	
48	## Recommend
… [4136 chars truncated]
```

</details>

**Tool: Bash**

```
{
 "command": "ls \"C:/Users/Wolf/.claude/gsd-core/bin/\" 2>&1 | head; ls C:/Projects/KAS-Knowledge-Assimilation/.planning/research 2>&1",
 "description": "Check GSD tools and research dir"
}
```

**Tool: WebFetch**

```
{
 "url": "https://www.sqlite.org/useovernet.html",
 "prompt": "What does SQLite officially say about using databases over network file systems (SMB) and WAL mode across machines? Quote key guidance."
}
```

**Tool: WebSearch**

```
{
 "query": "sqlite-vec vector search SQLite extension status python bge-m3 alternative",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "MCP python SDK FastMCP stdio server tools latest version",
 "mode": "standard"
}
```

<details><summary>Tool result (error)</summary>

```
Exit code 2
check-latest-version.cjs
ensure-runtime-build.cjs
gsd-tools.cjs
gsd_run
lib
shared
verify-reapply-patches.cjs
ls: cannot access 'C:/Projects/KAS-Knowledge-Assimilation/.planning/research': No such file or directory
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "sqlite-vec vector search SQLite extension status python bge-m3 alternative"

Links: [{"title":"sqlite vec","url":"https://github.com/Mu-L/sqlite-vec"},{"title":"An extremely small, \"fast enough\" vector search SQLite extension that runs","url":"https://github.com/asg017/sqlite-vec"},{"title":"sqlite vec","url":"https://github.com/vlasky/sqlite-vec"},{"title":"sqlite vec","url":"https://github.com/pjlsergeant/sqlite-vec"},{"title":"sqlite vector","url":"https://docsearch.algolia.com/mcp/docs/repo/sqliteai/sqlite-vector"},{"title":"sqlite vector","url":"https://github.com/sqliteai/sqlite-vector"},{"title":"sqlite vec","url":"https://gitee.com/minrag/sqlite-vec"},{"title":"sqlite vec","url":"https://github.com/yeus/sqlite-vec"},{"title":"sqlite vec","url":"https://builders.mozilla.org/project/sqlite-vec/"},{"title":"SQLite User Forum","url":"https://sqlite.org/forum/forumpost/9fea7e0fbb6ddd2f"},{"title":"sqlite vector","url":"https://github.com/pikammmmm/sqlite-vector"},{"title":"www.drupal.org","url":"https://www.drupal.org/project/ai_vdb_provider_sqlite/issues/3570673"},{"title":"sqlite.org","url":"https://sqlite.org/vec1/doc/trunk/doc/vec1.md"},{"title":"github.com","url":"https://github.com/1yefuwang1/vectorlite"},{"title":"sqlite vec","url":"https://pkg.go.dev/github.com/hanzoai/sqlite-vec"},{"title":"raw.githubusercontent.com","url":"https://raw.githubusercontent.com/asg017/sqlite-vec/main/README.md"},{"title":"sqlite vss","url":"https://docsearch.algolia.com/mcp/docs/repo/asg017/sqlite-vss"},{"title":"sqliteai vector","url":"https://pypi.org/project/sqliteai-vector/"},{"title":"sqlite vector","url":"https://github.com/ntklink/sqlite-vector"}]

The search didn't turn up anything specific about bge-m3 compatibility, so the notes below cover only the extension options.

- **sqlite-vec (asg017)** is still pre-v1. The maintainers warn that breaking changes may arrive, and the project lists float, int8, and binary vectors in `vec0` virt
… [1305 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
SQLite's guidance is that using a database file on a network filesystem, including SMB shares, is unsafe and at the user's risk. The page doesn't name SMB specifically, but its warnings cover network filesystems generally.

**On network filesystems**

- "Rely upon it at your (and your customers') peril." The page says that sync and locking reliability "vary among implementations and installations," and that the design assumptions "may hold more true where an application is tested than where it is relied upon."
- "the SQLite library is not tested in across-a-network scenarios, nor is that reasonably possible. Hence, use of a remote database is done **at the user's risk**."
- Network packet problems can cause "outright data loss" and out-of-order writes, and "those [exclusive file locks] have been known to operate incorrectly for some network filesystems. This has led to database corruption."
- "Network filesystems do not support the ability to do simultaneous reads and writes while at the same time keeping the database consistent."

**On WAL mode across machines**

The page does not endorse WAL for multi-machine access. Its only WAL recommendation requires that all database access happen on the machine that stores the file:

> "Host an SQLite database in WAL mode, but do all reads and writes from processes on the same machine that stores the database file. Implement a proxy that runs on the database machine that relays read/write requests from remote machines."

**Recommended alternatives**

1. "Use a client/server database engine. PostgreSQL is an excellent choice."
2. WAL mode behind a proxy on the database host, as quoted above.
3. Rollback mode, which allows "multiple simultaneous readers or one writer, but not simultaneous readers and writers."

**Bottom line**

> "If your data lives on a different machine from your application, then you should consider a client/server database. SQLite is designed for situations where the data and application coexist on the same
… [203 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "MCP python SDK FastMCP stdio server tools latest version"

Links: [{"title":"python sdk","url":"https://github.com/Wh1isper/python-sdk"},{"title":"python sdk","url":"https://github.com/pawbhard/python-sdk"},{"title":"Model Context Protocol SDK","url":"https://pypi.python.org/pypi/mcp"},{"title":"python sdk","url":"https://gitee.com/rooky-top/python-sdk"},{"title":"python sdk","url":"https://github.com/sd2k/python-sdk"},{"title":"pypi.org","url":"https://pypi.org/project/hud-mcp-python-sdk/2.14.2/"},{"title":"pypi.org","url":"https://pypi.org/pypi/mcp"},{"title":"# MCP Python SDK","url":"https://huggingface.co/spaces/burtenshaw/strava-mcp/raw/main/ai-docs/mcp-repo-README.md"},{"title":"mcp python sdk","url":"https://github.com/beyonddream/mcp-python-sdk"},{"title":"pypi.org","url":"https://pypi.org/project/mcp/1.30.0/"},{"title":"mcp python sdk","url":"https://github.com/hmwildermuth/mcp-python-sdk"},{"title":"mcp python sdk","url":"https://gitee.com/sieding/mcp-python-sdk"},{"title":"mcp python sdk","url":"https://github.com/brunnelu/mcp-python-sdk"},{"title":"MCP Python SDK","url":"https://pypi.org/project/mcp/1.29.1/"},{"title":"python sdk","url":"https://github.com/jc-su/python-sdk"},{"title":"python sdk","url":"https://gitee.com/cangmj/python-sdk"},{"title":"python sdk","url":"https://github.com/wooxus/python-sdk"},{"title":"llms full","url":"https://py.sdk.modelcontextprotocol.io/v2/llms-full.txt"}]

The latest `mcp` package on PyPI is 1.30.0, but the sources conflict on which major line is current. One PyPI page says v2 is the current stable release, while the v2 documentation says v1.x is the current stable release. Both agree that a plain install still gives you v1.x.

- **Versions:** A PyPI page lists mcp-1.30.0.tar.gz as a release. Another PyPI page describes v1.x, the maintenance line of the MCP Python SDK, and says v2 is the current stable release. The v2 docs, however, label themselves in-development and point to v1.x as t
… [1053 chars truncated]
```

</details>

**Tool: Write**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/ARCHITECTURE.md",
 "content": "# Architecture Research\n\n**Domain:** Local-first knowledge assimilation engine (connectors -> staged raw -> records -> content-addressed blob repo -> media processing -> labeling -> embeddings -> CLI/MCP), one SQLite DB + blob repo per corpus, orchestrated from a GPU-less laptop (Note5) with GPU stages executed on a remote RTX 4090 (DCS4)\n**Researched:** 2026-11-28\n**Confidence:** MEDIUM-HIGH. HIGH on the SQLite single-writer rule (official docs) and on the stage/ledger/CAS patterns (long-established practice, proven in GTM). MEDIUM on the remote spool protocol details (designed here from standard patterns; Windows/SMB behaviour needs a spike). LOW on Python 3.13 wheel availability for the GPU stack on DCS4 (not verified; see Open Questions).\n\n## Standard Architecture\n\nSystems of this kind (ETL-for-knowledge, \"personal data lake\", RAG ingestion pipelines) converge on the same shape: **pluggable connectors feed an idempotent, ledger-driven stage pipeline; everything lands in a content-addressed store plus one relational index; heavy compute is isolated behind a job boundary; reads go through a thin access layer.** KAS's 8-stage GTM standard already is this shape. The new architectural problem KAS adds is that the **data lives on the client (Note5) while the GPU lives elsewhere (DCS4)**. The recommendation below resolves that with one hard rule:\n\n> **Single-writ
… [45369 chars truncated]
```

<details><summary>Tool result</summary>

```
File created successfully at: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/ARCHITECTURE.md (file state is current in your context — no need to Read it back)
```

</details>

**Tool: SubagentHandback**

```
{
 "message": "## RESEARCH COMPLETE\n\n**Project:** KAS Knowledge Assimilation\n**Dimension:** Architecture\n**Confidence:** MEDIUM-HIGH. HIGH on the SQLite single-writer rule (SQLite docs) and the stage/ledger/CAS patterns. MEDIUM on the spool protocol (my own design, not yet tested over SMB). LOW on whether Python 3.13 wheels exist for the GPU stack.\n\nFile written: `C:/Projects/KAS-Knowledge-Assimilation/.planning/research/ARCHITECTURE.md`. I did not commit. I used web research only for the SQLite network-filesystem warning, sqlite-vec/vec1 status and MCP SDK versions. The rest comes from the seed plan and standard patterns, and the file says so in its Sources section.\n\n### Key findings\n\n- **Single-writer rule.** `kas.db` and the blob repo are only opened on the machine that owns the corpus. SQLite's docs call a database on a network filesystem \"at the user's risk\", and WAL needs same-host shared memory. DCS4 therefore never touches the DB; GPU work crosses machines only as small job bundles, and Note5 ingests results in its own transaction.\n- **Remote GPU dispatch.**\n  - A file spool hosted on DCS4 carries the jobs. Note5 reaches it as a path (SMB share) and the DCS4 worker sees it as a local folder. Note5 always initiates, because it is a laptop that sleeps.\n  - Inputs go into a content-addressed cache by SHA-256. `request.json` is published last, `RESULT.json` is written last, and Note5 pulls results, verifies hashes and sends an ack.\n  - `job_key` is a hash 
… [4926 chars truncated]
```

<details><summary>Tool result</summary>

```
{"success":true,"message":"Report delivered to your caller."}
```

</details>
