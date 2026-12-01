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

## Start a corpus

Each project gets its own corpus folder and its own `kas.db`; nothing is shared with other projects. Run from the KAS repo (`D:\Projects\KAS-Knowledge-Assimilation` on DCS4):

```
.venv\Scripts\python.exe kas\kas.py --project GTM-test init
.venv\Scripts\python.exe kas\kas.py --project GTM-test status
```

- `init` creates `C:\KAS-Corpus\GTM-test\` with `raw\` (files to import), `media\` (audio, frames, transcripts), `lessons\` (readable `.md`), `repo\` (content-addressed copies), an empty `kas.db` with the current schema, and `project.json` (`name`, `created`, `describe_prompt`: `null` = the default prompt). Running it again changes nothing.
- `status` prints `items=N described=N embedded=N`.
- `--project` takes letters, digits, `_` and `-` (at most 40). `--corpus-root <folder>` puts the corpus somewhere other than `C:\KAS-Corpus`, e.g. a temp folder for a try-out.
- Other commands run the existing KAS module on your corpus only (any further arguments are passed on):
  `assimilate` (assimilate.py), `describe` (describe_course.py), `embed` (embed.py), `query "<text>"` (describe_course.py query), `browse` (browse.py).

Not built yet (step 7 plans 02–03): `import` adapters (a folder of files, `.eml`/`.mbox`), `media` (audio/video), a per-project describe prompt file, and the GPU path through the shared queue (`gpu.lock`). Until then, `describe`/`embed` need a free GPU: ask KAS's owner first.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-12-01 00:39 | Claude (gpu-Gaia, step 7 plan 01) | New: Start a corpus (kas/kas.py --project init/status/commands) |
| v01 | 2026-12-01 00:25 | Claude (migrate-Maya, plan 05) | New: Browse a corpus (kas/browse.py) |
