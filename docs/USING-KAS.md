# Using KAS

## Browse a corpus

A small read-only web page over any KAS SQLite index (stdlib only, loopback only):

```
.venv\Scripts\python.exe kas\browse.py --db C:\KAS-Corpus\learning\kas.db --port 7790
.venv\Scripts\python.exe kas\browse.py --db C:\KAS-Corpus\Infonova\_index\infonova-index.db --port 7791
```

Then open http://127.0.0.1:7790/ (or :7791). Pages:

- **tables**: every table with an approximate row count; click one to page through it, with filters on columns named like source, date, sender, client, company or kind.
- **search**: full-text search over the FTS5 tables (all words must appear), with highlighted snippets and the time taken. Hits that are `item:<id>` open the item page.
- **item**: the item's metadata (including `local_path`), its description when one exists, and its full text.
- **people**: shown only when the DB has a people, persons or contacts table.

Safety: the DB is opened with `mode=ro` and `query_only`, one connection per request, closed right after, and every query has a time cap. So the writers (the GPU queue for kas.db, GTM for the Infonova index) are never blocked and their WAL checkpoints are never held. The browser writes nothing.

On DCS4 both run detached (`Start-Process`) and log to `C:\KAS-Corpus\learning\browse*.log`. Stop them (`Stop-Process -Id <pid>`) before moving or renaming the corpus folder.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v01 | 2026-12-01 00:25 | Claude (migrate-Maya, plan 05) | New: Browse a corpus (kas/browse.py) |
