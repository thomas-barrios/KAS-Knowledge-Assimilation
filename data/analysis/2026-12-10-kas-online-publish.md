# KAS online: publishing the index and corpus

**TL;DR:** host the text part of the corpus on Cloudflare: D1 for text and full-text search, Vectorize for semantic search, Workers AI bge-m3 to embed queries, a Worker for the search page and MCP endpoint, and Access for the login. Search then runs without DCS4 or Note5. DCS4 is needed only to publish updates. Videos stay offline, and the corpus stays private because it is paid course content.

## ONLINE-1-requirement

*   Search and citations must work with DCS4 and Note5 both off.
*   Access only for the user, behind a login. SmartLeilões is paid content, so nothing is public.
*   Usable from a phone browser and from Claude on any device (MCP).

## ONLINE-2-what-goes-online

| Part | Goes online | Where | Size (estimate) |
| --- | --- | --- | --- |
| Lessons, transcripts, facts, citations (`kas.db` tables) | yes | D1 | `kas.db` on Note5 is 24 MB (copy from Nov 30, before the full run); full corpus without media: hundreds of MB |
| Embeddings (bge-m3, 1024 dims) | yes | Vectorize | one vector per chunk |
| Frame thumbnails at the cited `@mm:ss` | optional | R2 | small (compressed JPGs) |
| Videos (282 files, 199.7 GB) | no | DCS4 only | n/a |

## ONLINE-3-architecture

*   **D1** (managed SQLite) holds the export from `kas.db`. FTS5 is supported, so the current phrase search carries over unchanged.
*   **Vectorize** holds the chunk vectors, keyed by `ref` + `chunk`.
*   **Workers AI `@cf/baai/bge-m3`** embeds queries. It is the same model `kas/embed.py` uses through Ollama, so no local GPU is needed at query time.
*   **Worker** with three routes:
    *   `/` is the search page.
    *   `/api/search?q=&k=` returns hybrid FTS plus vector results, each with a lesson and `@mm:ss` citation.
    *   `/mcp` is a remote MCP server with `search` and `get_lesson` tools.
*   **Cloudflare Access** puts an email login in front of the whole Worker. Claude's MCP connector uses an Access service token.
*   **Publish:** `kas/publish.py` runs on DCS4 after each corpus run. It sends changed rows to D1 and changed vectors to Vectorize (upsert by `ref`). It is the only part that needs DCS4.

## ONLINE-4-risks

*   **Embedding drift.** Ollama's bge-m3 (GGUF) and Workers AI's bge-m3 may not give identical vectors. Test: run 20 known queries both ways and compare the top-5 citations. If they differ, re-embed the corpus on Workers AI (estimated a few cents at this size) and keep the cloud vectors only.
*   **Third-party copy.** The course text sits on Cloudflare. That is acceptable only with Access enforced on every route, and the test in ONLINE-6 checks it.
*   **Staleness.** The online copy is only as fresh as the last publish. The Worker shows the last publish date on the page.
*   **Limits.** D1 allows 10 GB per database and Vectorize 5M vectors per index on the paid plan (free tier smaller). The text corpus should fit easily; check after step 5.

## ONLINE-5-alternatives-considered

| Option | Why not first choice |
| --- | --- |
| Supabase (Postgres, pgvector, FTS, built-in auth) | Query embedding needs a separate service (re-embed on Hugging Face or OpenAI); free tier caps the database at 500 MB |
| Turso + Vercel | Closest to the current SQLite code, but the login and query embedding have to be built |
| Claude artifact or doc | No real search, and too small for the corpus; useful only for a summary |
| Tunnel to DCS4 | Fails the requirement: depends on DCS4 being on |

## ONLINE-6-steps (proposed PLAN.md step 6, after step 5's audit)

| # | Step | Done when |
| --- | --- | --- |
| 6.1 | **Account.** Cloudflare account; API token limited to D1, Vectorize, Workers AI, Workers and Access | Token stored in `secrets`, never logged |
| 6.2 | **Export.** `kas/publish.py`: `kas.db` → D1 schema + rows, vectors → Vectorize | Row and vector counts online match `kas.db` |
| 6.3 | **Drift test.** 20 queries, Ollama vs Workers AI | Same top-5 citations on at least 18 of 20, or re-embed done |
| 6.4 | **Worker.** Search page, `/api/search`, `/mcp` | FTS phrase returns `@mm:ss`; "desocupação" returns the same cited facts as the local search |
| 6.5 | **Access.** Email login + MCP service token | Without a login, every route returns 403; from a phone with DCS4 and Note5 off, search works |

## ONLINE-7-decisions

*   **KAS-Decision1-cloud-host:** where the corpus lives online.
    *   **a (recommended): Cloudflare.** Same embedding model, built-in login, low or no cost. Needs an account and a token.
    *   b: Supabase. Needs re-embedding and has a 500 MB free cap.
    *   c: Turso + Vercel. The login and query embedding have to be built.
*   **KAS-Decision2-plan-step:** add this to `PLAN.md`.
    *   **a (recommended): step 6, after step 5's audit.**
    *   b: start now, alongside step 5.
*   **KAS-Decision3-thumbnails:** frame thumbnails in R2.
    *   **a (recommended): later,** only if the citations need them.
    *   b: now, as part of 6.2.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v01 | 2026-12-10 | Claude (on the user's request) | Proposal: publish the KAS index and corpus online without DCS4 or Note5 |
