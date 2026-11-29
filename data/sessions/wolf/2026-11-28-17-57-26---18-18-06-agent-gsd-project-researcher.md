# Subagent: gsd-project-researcher — Pitfalls research

- Session: [Note5 project location](<2026-11-28-17-57-26---00-Note5-project-location.md>)
- Agent: `a4d46b12c00a1039b`
- Model: sonnet
- Mode: background
- Start: 2026-11-28T21:18:06.737Z
- End: 2026-11-28T21:23:42.555Z

---

## 🧑 User — 2026-11-28 18:18

> <research_type>
> Project Research — Pitfalls dimension for a local-first knowledge assimilation engine: course-platform video ingestion (Curseduca / Bunny Stream HLS, browser-session reuse), faster-whisper large-v3 transcription of Portuguese/English audio, pyannote diarization, LLM fact extraction with timestamp citations, bge-m3 embeddings, SQLite FTS5, MCP server access, and remote GPU dispatch from a GPU-less Windows laptop to a Windows RTX 4090 box.
> </research_type>
>
> <milestone_context>
> Greenfield: What do these projects commonly get wrong? Critical mistakes? Include Windows-specific issues (paths, CUDA/cuDNN for faster-whisper and pyannote, long paths, file locking), session-token handling, disk exhaustion with ~50+ GB of kept video on an 85 GB-free drive, and citation drift (timestamps/frames not matching facts).
> </milestone_context>
>
> <question>
> What do these projects commonly get wrong? Critical mistakes?
> </question>
>
> <required_reading>
> - C:/Projects/KAS-Knowledge-Assimilation/.planning/PROJECT.md (Project context)
> - C:/Projects/KAS-Knowledge-Assimilation/PLAN.md (detailed seed plan; GTM findings in §2)
> </required_reading>
>
> <downstream_consumer>
> Your PITFALLS.md prevents mistakes in roadmap/planning. For each pitfall:
> - Warning signs (how to detect early)
> - Prevention strategy (how to avoid)
> - Which phase should address it
> </downstream_consumer>
>
> <quality_gate>
> - [ ] Pitfalls are specific to this domain (not generic advice)
> - [ ] Prevention strategies are actionable
> - [ ] Phase mapping included where relevant
> </quality_gate>
>
> <output>
> Write to: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/PITFALLS.md
> Use template: C:/Users/Wolf/.claude/gsd-core/templates/research-project/PITFALLS.md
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
 "file_path": "C:/Users/Wolf/.claude/gsd-core/templates/research-project/PITFALLS.md"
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
1	# Pitfalls Research Template
2	
3	Template for `.planning/research/PITFALLS.md` — common mistakes to avoid in the project domain.
4	
5	<template>
6	
7	`​``markdown
8	# Pitfalls Research
9	
10	**Domain:** [domain type]
11	**Researched:** [date]
12	**Confidence:** [HIGH/MEDIUM/LOW]
13	
14	## Critical Pitfalls
15	
16	### Pitfall 1: [Name]
17	
18	**What goes wrong:**
19	[Description of the failure mode]
20	
21	**Why it happens:**
22	[Root cause — why developers make this mistake]
23	
24	**How to avoid:**
25	[Specific prevention strategy]
26	
27	**Warning signs:**
28	[How to detect this early before it becomes a problem]
29	
30	**Phase to address:**
31	[Which roadmap phase should prevent this]
32	
33	---
34	
35	### Pitfall 2: [Name]
36	
37	**What goes wrong:**
38	[Description of the failure mode]
39	
40	**Why it happens:**
41	[Root cause — why developers make this mistake]
42	
43	**How to avoid:**
44	[Specific prevention strategy]
45	
46	**Warning signs:**
47	[How to detect this early before it becomes a problem]
48	
49	**Phase to address:**
50	[Which roadmap phase should prevent this]
51	
52	---
53	
54	### Pitfall 3: [Name]
55	
56	**What goes wrong:**
57	[Description of the failure mode]
58	
59	**Why it happens:**
60	[Root cause — why developers make this mistake]
61	
62	**How to avoid:**
63	[Specific prevention strategy]
64	
65	**Warning signs:**
66	[How to detect this early before it becomes a problem]
67	
68	**Phase to address:**
69	[Which roadmap phase should prevent this]
70	
71	---
72	
73	[Continue for all critical pitfalls...]
74	
75	## Technical Debt Patterns
76	
77	Shortcuts that seem reasonable but create long-term problems.
78	
79	| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
80	|----------|-------------------|----------------|-----------------|
81	| [shortcut] | [benefit] | [cost] | [conditions, or "never"] |
82	| [shortcut] | [benefit] | [cost] | [conditions, or "never"] |
83	| [shortcut] | [benefit] | [cost] | [conditions, or "never"
… [4182 chars truncated]
```

</details>

**Tool: WebSearch**

```
{
 "query": "faster-whisper CTranslate2 Windows cuDNN 9 CUDA 12 cublas64_12.dll cudnn_ops64_9.dll error pyannote torch conflict",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "pyannote speaker-diarization-community-1 requirements torchaudio Windows symlink HuggingFace cache WinError 1314",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "faster-whisper hallucination repetition loops condition_on_previous_text vad_filter word_timestamps drift long audio",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "Bunny Stream HLS token authentication expiring playlist m3u8 yt-dlp ffmpeg download segments",
 "mode": "standard"
}
```

<details><summary>Tool result</summary>

```
Web search results for query: "faster-whisper CTranslate2 Windows cuDNN 9 CUDA 12 cublas64_12.dll cudnn_ops64_9.dll error pyannote torch conflict"

Links: [{"title":"github.com","url":"https://github.com/OpenNMT/CTranslate2/issues/1630"},{"title":"github.com","url":"https://github.com/SYSTRAN/faster-whisper/issues/1276"},{"title":"Could Not Locate cudnn_ops64_9.dll? Fix the cuDNN 9 Error in Faster-Whisper, WhisperX, and CTranslate2 (2026)","url":"https://runaihome.com/blog/cudnn-ops64-9-dll-error-fix-2026/"},{"title":"redirect.github.com","url":"https://redirect.github.com/SYSTRAN/faster-whisper/issues/153"},{"title":"redirect.github.com","url":"https://redirect.github.com/SYSTRAN/faster-whisper/issues/806"},{"title":"redirect.github.com","url":"https://redirect.github.com/SYSTRAN/faster-whisper/issues/71"},{"title":"github.com","url":"https://github.com/OpenNMT/CTranslate2/issues/1806"},{"title":"github.com","url":"https://github.com/SYSTRAN/faster-whisper/issues/71"},{"title":"Hi Everyone,","url":"https://github.com/SYSTRAN/faster-whisper/issues/1086"},{"title":"faster whisper install guide","url":"https://www.qwe.edu.pl/ai-tools/faster-whisper-install-guide/"},{"title":"redirect.github.com","url":"https://redirect.github.com/SYSTRAN/faster-whisper/issues/829"},{"title":"faster whisper","url":"https://pypi.org/project/faster-whisper"},{"title":"Faster Whisper transcription with CTranslate2","url":"https://pypi.org/project/faster-whisper2/"},{"title":"Faster Whisper: Could not load library cudnn","url":"https://discuss.huggingface.co/t/faster-whisper-could-not-load-library-cudnn/41946"},{"title":"github.com","url":"https://github.com/rakuri255/UltraSinger/issues/130"},{"title":"stncp.dns-dynamic.net","url":"https://github.stncp.dns-dynamic.net/SYSTRAN/faster-whisper/issues/1080"},{"title":"faster whisper","url":"https://github.com/InaKrapp/faster-whisper"},{"title":"Releases: Purfview/whisper-standalone-win","url":"https://github.com/Purfview/whisper-standalone-win
… [1610 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "Bunny Stream HLS token authentication expiring playlist m3u8 yt-dlp ffmpeg download segments"

Links: [{"title":"docs.bunny.net","url":"https://docs.bunny.net/cdn/security/token-authentication/advanced"},{"title":"> ## Documentation Index","url":"https://docs.bunny.net/cdn/security/token-authentication/advanced.md"},{"title":"> ## Documentation Index","url":"https://bunny.net/docs/cdn/security/token-authentication/advanced.md"},{"title":"Token authentication","url":"https://docs.bunny.net/docs/token-authentication"},{"title":"> ## Documentation Index","url":"https://gcore.com/docs/streaming/interaction-with-cdn/token-auto-refresh.md"},{"title":"google.cloud.visionai v1.types.GenerateStreamHlsTokenResponse","url":"https://cloud.google.com/python/docs/reference/google-cloud-visionai/0.1.2/google.cloud.visionai_v1.types.GenerateStreamHlsTokenResponse"},{"title":"> ## Documentation Index","url":"https://gcore.com/docs/cdn/video-cdn/secure-token-auto-refresh.md"},{"title":"> ## Documentation Index","url":"https://docs.bunny.net/stream/security.md"},{"title":"> ## Documentation Index","url":"https://bunny.net/docs/stream/security.md"},{"title":"token auto refresh","url":"https://gcore.com/docs/streaming/interaction-with-cdn/token-auto-refresh"},{"title":"secure token auto refresh","url":"https://gcore.com/docs/cdn/video-cdn/secure-token-auto-refresh"},{"title":"DEV Community","url":"https://dev.to/masonwritescode/lock-down-hls-playback-with-jwt-signed-urls-express-5-hlsjs-1an0"},{"title":"gist.github.com","url":"https://gist.github.com/jr-k/9a18af610bda4405a633aa403df16f48"},{"title":"bunny.net","url":"https://bunny.net/docs/stream/security"},{"title":"gist.github.com","url":"https://gist.github.com/mrbar42/09c149059f72da2f09e652d4c5079919"},{"title":"gist.github.com","url":"https://gist.github.com/saturngod/01ca507ee0134c38f85874cc4061b320"},{"title":"developers.cloudflare.com","url":"https://developers.cloudflare.com/stream/security"},{"ti
… [1954 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "pyannote speaker-diarization-community-1 requirements torchaudio Windows symlink HuggingFace cache WinError 1314"

Links: [{"title":"Pyannote/speaker-diarization - [WinError 1314] A required privilege is not held by the client","url":"https://discuss.huggingface.co/t/pyannote-speaker-diarization-winerror-1314-a-required-privilege-is-not-held-by-the-client/32624"},{"title":"huggingface.co","url":"https://huggingface.co/spaces/huggingface/InferenceSupport/discussions/5851"},{"title":"speaker-detection / README.md","url":"https://huggingface.co/aTrain-core/speaker-detection/blob/main/README.md"},{"title":"TorchCodec wheels","url":"https://discuss.pytorch.org/t/torchcodec-wheels/218578"},{"title":"speaker diarization community 1","url":"https://huggingface.co/pyannote/speaker-diarization-community-1"},{"title":"Hugging Face Forums","url":"https://discuss.huggingface.co/t/pyannotate-pipeline-not-working/134508/2"},{"title":"stillscript speaker diarization community 1","url":"https://huggingface.co/DanieClar/stillscript-speaker-diarization-community-1"},{"title":"spk diar c1 cold","url":"https://huggingface.co/lovehunter9/spk-diar-c1-cold"},{"title":"Automatic Speech Recognition","url":"https://huggingface.co/pyannote/speaker-diarization-community-1/tree/main"},{"title":"<p align=\"center\">","url":"https://cdn.jsdelivr.net/gh/pyannote/pyannote-audio@main/README.md"},{"title":"Pyannote Community-1 Core ML","url":"https://huggingface.co/aufklarer/Pyannote-Community-1-CoreML"},{"title":"www.github.com","url":"https://www.github.com/livepeer/ai-worker/issues/27"},{"title":"huggingface.co","url":"https://huggingface.co/pyannote"},{"title":"Module 'torchaudio' has no attribute 'AudioMetaData'","url":"https://discuss.huggingface.co/t/module-torchaudio-has-no-attribute-audiometadata/175647"},{"title":"pyannote audio","url":"https://docsearch.algolia.com/mcp/docs/repo/pyannote/pyannote-audio"},{"title":"raw.githubusercontent.com","url":"https://raw.
… [2484 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "faster-whisper hallucination repetition loops condition_on_previous_text vad_filter word_timestamps drift long audio"

Links: [{"title":"import itertools |","url":"https://huggingface.co/DuyTa/Vietnamese_ASR/blob/main/src/whisper_quant.py"},{"title":"huggingface.co","url":"https://huggingface.co/spaces/Tonic/WhisperFusionTest/blob/main/whisper_live/transcriber.py"},{"title":"Mapping the Podcast Ecosystem with the Structured Podcast Research Corpus","url":"https://arxiv.org/pdf/2411.07892"},{"title":"whisper hallucinations during silence","url":"https://www.popularai.org/p/whisper-hallucinations-during-silence"},{"title":"stable ts","url":"https://pypi.org/project/stable-ts/"},{"title":"huggingface.co","url":"https://huggingface.co/spaces/RaeesRSB/word-sub/blob/main/whisper_timestamped/transcribe.py"},{"title":"Stabilizing Timestamps for Whisper","url":"https://www.huggingface.co/rpayanm/stable-ts"},{"title":"File size: 29,302 Bytes","url":"https://huggingface.co/spaces/Jingkang/EgoGPT-7B/blame/main/egogpt/model/speech_encoder/transcribe.py"},{"title":"huggingface.co","url":"https://huggingface.co/spaces/MLSpeech/CarelessWhisper-low-latency-streaming/blob/main/whisper_stream/transcribe.py"},{"title":"Robust Speech Recognition via Large-Scale Weak Supervision","url":"https://arxiv.org/pdf/2212.04356"}]

The search turned up consistent guidance: turn on VAD first, then disable previous-text conditioning if loops persist. Most of the evidence is from code docstrings and one secondary blog, so I didn't find a primary faster-whisper troubleshooting page.

- **Conditioning:** The faster-whisper docstring says that passing the prior output as a prompt can make text inconsistent across windows, but the model becomes less likely to get stuck in failure loops like repetition or timestamp desync (disabling may make the text inconsistent across windows, but the model becomes less prone to getting stuck in a failure loop). A Hugging Face mirror of t
… [2190 chars truncated]
```

</details>

**Tool: WebSearch**

```
{
 "query": "pyannote-audio 4.0 torchcodec Windows ffmpeg shared DLL \"Could not load libtorchcodec\" fix",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "Ollama bge-m3 embeddings num_ctx truncation 8192 batch embed concurrency GPU memory unload keep_alive",
 "mode": "standard"
}
```

**Tool: WebSearch**

```
{
 "query": "SQLite FTS5 unicode61 remove_diacritics accents Portuguese search external content table triggers rebuild",
 "mode": "standard"
}
```

<details><summary>Tool result</summary>

```
Web search results for query: "SQLite FTS5 unicode61 remove_diacritics accents Portuguese search external content table triggers rebuild"

Links: [{"title":"SQLite User Forum","url":"https://sqlite.org/forum/forumpost/f99bd82fa3c06868?raw"},{"title":"Documentation Source Text","url":"https://www.sqlite.org/docsrc/info/34f973966af70008"},{"title":"sqlite.org","url":"https://sqlite.org/fts5.html"},{"title":"www.sqlite.org","url":"https://www.sqlite.org/src/info/06177f3f114b5d80"},{"title":"SQLite Forum","url":"https://sqlite.org/forum/forumpost/676b5ba481779fea?raw"},{"title":"fts5 and diacritics","url":"https://sqlite.org/forum/forumpost/676b5ba481?t=c"},{"title":"SQLite FTS5 Reference","url":"https://charleswiltgen.github.io/Axiom/reference/sqlite-fts-ref"},{"title":"SQLite Forum","url":"https://sqlite.org/forum/forumpost/bffb49557788119f?t=c&unf"},{"title":"sqlite.org","url":"https://sqlite.org/cgi/src/info/0d50172477064dce"},{"title":"Documentation Source Text","url":"https://www.sqlite.org/docsrc/info/f5d1d7106f1d1747"}]

The search turned up useful material on the configuration and the sync problem, but nothing Portuguese-specific.

**Tokenizer options:** By default, "unicode61" also removes all diacritics from Latin script characters. The option takes "0", "1" or "2", and the default value is "1". A later check-in added the "remove_diacritics=2" setting to both FTS5 and FTS3/4 (Add the "remove_diacritics=2" option to the unicode61 tokenizer in both FTS5 and FTS3/4.). I didn't find a source explaining how mode 2 differs from mode 1, so check the FTS5 docs before choosing it.

**Accent mismatches:** One forum user found that searching for "O" did not match "Ø" (in order to find 'Ø', I have to specifically search for 'Ø'.). This is a useful caution for characters that are not decomposed into a base letter. Portuguese letters such as ã, õ and ç are ordinary Latin letters with diacritics, so my expectation (not confirmed by these results) is that folding handles the
… [927 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "Ollama bge-m3 embeddings num_ctx truncation 8192 batch embed concurrency GPU memory unload keep_alive"

Links: [{"title":"Ollama Embeddings","url":"https://docs.spring.io/spring-ai/reference/api/embeddings/ollama-embeddings.html"},{"title":"docs.openclaw.ai","url":"https://docs.openclaw.ai/providers/ollama/advanced.md"},{"title":"# Set advanced parameters in ollama embeddings","url":"https://community.n8n.io/t/set-advanced-parameters-in-ollama-embeddings/203290.md"},{"title":"ollama-proxy-rs 0.1.1","url":"https://docs.rs/crate/ollama-proxy-rs/latest/source/README.md"},{"title":"docs.rs","url":"https://docs.rs/harn-vm/0.8.21/src/harn_vm/llm/api/ollama.rs.html"},{"title":"Ollama truncating input prompt context size #10500","url":"https://github.com/orgs/infiniflow/discussions/10500"},{"title":"harn-vm 0.8.64","url":"https://docs.rs/crate/harn-vm/0.8.64/source/src/llm/api/ollama.rs"},{"title":"harn-vm 0.8.93","url":"https://docs.rs/crate/harn-vm/0.8.93/source/src/llm/api/ollama.rs"},{"title":"docs.ollama.com","url":"https://docs.ollama.com/faq"},{"title":"langchain ollama.embeddings.OllamaEmbeddings","url":"https://python.langchain.com/api_reference/ollama/embeddings/langchain_ollama.embeddings.OllamaEmbeddings.html"},{"title":"SSD Nodes Learn Hosting plans →","url":"https://www.ssdnodes.com/learn/lang/zh-hans/ollama-context-length-num-ctx"},{"title":"SSD Nodes Learn Hosting plans →","url":"https://www.ssdnodes.com/learn/lang/ar/ollama-context-length-num-ctx"},{"title":"SSD Nodes Learn Hosting plans →","url":"https://www.ssdnodes.com/learn/lang/te/ollama-context-length-num-ctx"},{"title":"On this page","url":"https://docs.openclaw.ai/providers/ollama/advanced"},{"title":"Best Ollama Embedding Models 2026: 7 Benchmarked by MTEB Score, VRAM, and Dimensions","url":"https://www.morphllm.com/ollama-embedding-models"},{"title":"SSD Nodes Learn Hosting plans →","url":"https://www.ssdnodes.com/learn/lang/ru/ollama-context-length-num-ctx"},{"title
… [2684 chars truncated]
```

</details>

<details><summary>Tool result</summary>

```
Web search results for query: "pyannote-audio 4.0 torchcodec Windows ffmpeg shared DLL "Could not load libtorchcodec" fix"

Links: [{"title":"forum2 / torchcodec_windows_error_1.md","url":"https://huggingface.co/datasets/John6666/forum2/blob/main/torchcodec_windows_error_1.md"},{"title":"Cannot load torchcodec","url":"https://discuss.huggingface.co/t/cannot-load-torchcodec/169260/2"},{"title":"huggingface.co","url":"https://huggingface.co/spaces/huggingface/InferenceSupport/discussions/5851"},{"title":"Problem with pyannote/speaker-diarization-3.1","url":"https://discuss.huggingface.co/t/problem-with-pyannote-speaker-diarization-3-1/169415"},{"title":"Issue with TorchCodec when fine-tuning Whisper ASR model","url":"https://discuss.huggingface.co/t/issue-with-torchcodec-when-fine-tuning-whisper-asr-model/169315/2"},{"title":"Upload torchcodec_ffmpeg_win.md","url":"https://huggingface.co/datasets/John6666/forum2/commit/a606adf408e3088e18a484d0782ef7d812ac71de"},{"title":"Issue with TorchCodec when fine-tuning Whisper ASR model","url":"https://discuss.huggingface.co/t/issue-with-torchcodec-when-fine-tuning-whisper-asr-model/169315"},{"title":"Cannot load torchcodec","url":"https://discuss.huggingface.co/t/cannot-load-torchcodec/169260/4"},{"title":"Cannot load torchcodec","url":"https://discuss.huggingface.co/t/cannot-load-torchcodec/169260"},{"title":"TorchCodec wheels","url":"https://discuss.pytorch.org/t/torchcodec-wheels/218578"},{"title":"File size: 16,318 Bytes","url":"https://good23hfaccelerating.pages.dev/datasets/John6666/forum2/blame/main/torchcodec_windows_error_1.md"},{"title":"forum2 / torchcodec_windows_error_1.md","url":"https://hf-767.pages.dev/datasets/John6666/forum2/blob/main/torchcodec_windows_error_1.md"},{"title":"Problem with pyannote.audio==3.1.0","url":"https://discuss.huggingface.co/t/problem-with-pyannote-audio-3-1-0/169326/2"},{"title":"torchcodec windows error 1","url":"https://good23hfaccelerating.pages.dev/datasets/John6666/forum2/raw/mai
… [2087 chars truncated]
```

</details>

**Tool: Bash**

```
{
 "command": "GT=\"$HOME/.claude/gsd-core/bin/gsd-tools.cjs\"; [ -f \"$GT\" ] && { node \"$GT\" query classify-confidence --provider websearch; node \"$GT\" query classify-confidence --provider websearch --verified; } || echo \"shim not found at $GT\"",
 "description": "Classify confidence tier for web search provider"
}
```

<details><summary>Tool result</summary>

```
{
  "provider": "websearch",
  "package": null,
  "ecosystem": null,
  "legitimacyVerdict": null,
  "verified": false,
  "confidence": "LOW"
}{
  "provider": "websearch",
  "package": null,
  "ecosystem": null,
  "legitimacyVerdict": null,
  "verified": true,
  "confidence": "MEDIUM"
}
```

</details>

**Tool: Write**

```
{
 "file_path": "C:/Projects/KAS-Knowledge-Assimilation/.planning/research/PITFALLS.md",
 "content": "# Pitfalls Research\n\n**Domain:** Local-first knowledge assimilation engine: course-platform video ingestion (Curseduca / Bunny Stream HLS, browser-session reuse) -> faster-whisper large-v3 (PT/EN) -> pyannote diarization -> LLM fact extraction with timestamp citations -> bge-m3 + SQLite FTS5 -> CLI/MCP; GPU work dispatched from a GPU-less Windows laptop (Note5) to a Windows RTX 4090 box (DCS4)\n**Researched:** 2026-11-28\n**Confidence:** MEDIUM overall. Findings tagged `[GTM]` are proven in the project's own history (PLAN.md section 2). Findings tagged `[WEB]` were cross-checked by web search only (tier MEDIUM at best, per the confidence seam). Findings tagged `[EXP]` come from domain experience and are marked \"verify in phase\" where cheap to test. Nothing here was verified against live Curseduca endpoints.\n\nPhase numbers follow PLAN.md section 6 (0 Scaffold, 1 Core, 2 Media, 3 Curseduca, 4 Label+search+access, 5 GPU queue, 6 Full course).\n\n---\n\n## Roadmap-Level Findings (read first)\n\nThree things in the current phase plan are themselves pitfalls:\n\n1. **Phase 2 cannot be verified without remote GPU, but the GPU queue is Phase 5.** Note5 has no GPU, and Phase 2's \"done when\" (a local MP4 -> transcript + FTS hit) needs faster-whisper on DCS4. Phases 2-4 will therefore be driven by ad-hoc ssh/copy, which is exactly how KAS collides with GTM's live GPU runs on DCS
… [56134 chars truncated]
```

<details><summary>Tool result</summary>

```
File created successfully at: C:/Projects/KAS-Knowledge-Assimilation/.planning/research/PITFALLS.md (file state is current in your context — no need to Read it back)
```

</details>

**Tool: SubagentHandback**

```
{
 "message": "## RESEARCH COMPLETE (Pitfalls dimension)\n\n**Project:** KAS Knowledge Assimilation\n**Mode:** Ecosystem, pitfalls dimension only. I wrote only PITFALLS.md.\n**Confidence:** MEDIUM overall. Findings are tagged by source:\n- `[GTM]` means proven in your own GTM runs (PLAN.md section 2).\n- `[WEB]` means checked by web search only. The confidence tool rates that LOW, or MEDIUM when cross-checked.\n- `[EXP]` means domain experience, marked \"verify in phase\" where a cheap test exists.\n\nNothing was checked against live Curseduca endpoints.\n\n### Key findings (roadmap-level)\n1. **Phase 2 can't be verified without remote GPU, but the GPU queue is Phase 5.**\n   - Note5 has no GPU, so Phase 2's \"local MP4 to transcript\" goal needs DCS4.\n   - Without a guard, Phases 2-4 run ad hoc over ssh and collide with GTM's live GPU runs.\n   - Pull a minimal dispatch contract and a foreign-GPU-process guard into Phase 2. Phase 5 then generalizes it.\n2. **Citation drift is the top critical pitfall, and it is decided in Phases 1-2, not Phase 4.**\n   - The LLM must never emit `t`. It cites transcript segment IDs, and the system resolves times from integer-millisecond segments.\n   - Every fact carries a verbatim `quote`, and a substring check against the cited segments acts as a hard gate.\n   - Transcripts and facts are versioned by input hash, stage and params.\n   - Add an audio/video offset test fixture (beep and flash with a deliberate 0.5 s offset) and a hand-verifi
… [4132 chars truncated]
```

<details><summary>Tool result</summary>

```
{"success":true,"message":"Report delivered to your caller."}
```

</details>
