# Using KAS

## Browse a corpus

A small read-only web page over any KAS SQLite index (stdlib only, loopback only):

```
.venv\Scripts\python.exe kas\browse.py --db C:\KAS-Corpus\ROI-Investments\Smart-Leiloes\kas.db --port 7790
.venv\Scripts\python.exe kas\browse.py --db C:\KAS-Corpus\Infonova\_index\infonova-index.db --port 7791
```

Then open http://127.0.0.1:7790/ (or :7791). Pages:

- **tables**: every table with an approximate row count; click one to page through it, with filters on columns named like source, date, sender, client, company or kind.
- **search**: full-text search over the FTS5 tables (all words must appear), with highlighted snippets and the time taken. Hits that are `item:<id>` open the item page.
- **item**: the item's metadata (including `local_path`), its description when one exists, and its full text.
- **people**: shown only when the DB has a people, persons or contacts table.

Safety: the DB is opened with `mode=ro` and `query_only`, one connection per request, closed right after, and every query has a time cap. So the writers (the GPU queue for kas.db, GTM for the Infonova index) are never blocked and their WAL checkpoints are never held. The browser writes nothing.

On DCS4 both run detached (`Start-Process`) and log to `C:\KAS-Corpus\ROI-Investments\Smart-Leiloes\browse*.log`. Stop them (`Stop-Process -Id <pid>`) before moving or renaming the corpus folder.

## Start a corpus

Each project gets its own corpus folder and its own `kas.db`; nothing is shared with other projects. Run from the KAS repo (`D:\Projects\KAS-Knowledge-Assimilation` on DCS4):

```
.venv\Scripts\python.exe kas\kas.py --project GTM-test init
.venv\Scripts\python.exe kas\kas.py --project GTM-test status
```

- `init` creates `C:\KAS-Corpus\GTM-test\` with `raw\` (files to import), `media\` (audio, frames, transcripts), `lessons\` (readable `.md`), `repo\` (content-addressed copies), an empty `kas.db` with the current schema, and `project.json` (`name`, `created`, `describe_prompt`: `null` = the default prompt). Running it again changes nothing.
- `status` prints `items=N described=N embedded=N`.
- `--project` takes letters, digits, `_` and `-` (at most 40). `--corpus-root <folder>` puts the corpus somewhere other than `C:\KAS-Corpus`, e.g. a temp folder for a try-out. A corpus may sit under a company folder (`C:\KAS-Corpus\<company>\<project>`): `--project` finds it either way, and `--company <C>` picks or creates that layout. To move a corpus, use `kas\move_corpus.py --src <old> --dst <new>` (backs up kas.db, rewrites its stored paths).
- Other commands run the existing KAS module on your corpus only (any further arguments are passed on):
  `assimilate` (assimilate.py), `describe` (describe_course.py), `embed` (embed.py), `query "<text>"` (describe_course.py query), `browse` (browse.py).

Not built yet (step 7 plan 03): `media` (audio/video transcription), a per-project describe prompt file, and the GPU path through the shared queue (`gpu.lock`). Until then, `describe`/`embed` need a free GPU: ask KAS's owner first.

## Import files and mail

```
.venv\Scripts\python.exe kas\kas.py --project GTM-test import D:\some\folder
.venv\Scripts\python.exe kas\kas.py --project GTM-test import D:\mail\export --kind mail --label ana-inbox
```

- The source folder is only read. Every file is hashed (SHA-256) and copied once into `<corpus>\repo\<ab>\<sha>.<ext>`; a second copy of the same bytes anywhere (another file or a mail attachment) is registered with `dup_of` and not stored again.
- `--kind all` (default) takes files and mail, `files` only files, `mail` only `.eml` files and `.mbox` mailboxes. `--label` names the source (default: the folder name); files go in as `files:<label>`, mail as mailbox `<label>`.
- Text you can search right away: txt, md, csv, json, html and similar as-is; docx, xlsx, pptx from their XML; pdf through `pdftotext` when it is on PATH (else the PDF is registered without text and counted `pdf_no_text`). Audio/video are registered as media with no text (plan 03 transcribes them). exe, dll, archives and similar are skipped.
- Each mail gets sender, recipients, date, subject and its body as text; each attachment becomes an item linked to its message (`extra.msg`).
- Re-running is safe: inputs with the same bytes are `same` and untouched, changed bytes are `changed`, and only new and changed rows get status `fetched`, so the next describe/embed takes exactly those.
- The last line is the tally: `new=N changed=N same=N dup=N pdf_no_text=N attachments=N att_dup=N inputs=N`.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v04 | 2026-12-10 16:27 | Claude | Smart-Leiloes path under ROI-Investments; company layout (--company) and move_corpus.py; 16:30 folder renamed ROI-Investments |
| v03 | 2026-12-01 17:12 | Claude (KAS migrate lane, step 6) | Corpus path learning -> Smart-Leiloes (browse commands, log path) |
| v02 | 2026-12-01 00:39 | Claude (gpu-Gaia, step 7 plan 01) | New: Start a corpus (kas/kas.py --project init/status/commands); 00:44 Import files and mail (kas.py import, plan 02) |
| v01 | 2026-12-01 00:25 | Claude (migrate-Maya, plan 05) | New: Browse a corpus (kas/browse.py) |
