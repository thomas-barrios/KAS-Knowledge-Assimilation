# gpu-Gaia step 7 brief: plan 02, import a folder of files and e-mail into a project corpus, incrementally (plan 01 done fe2f0e6)

Lane: gpu-Gaia (second brief; the step 5 brief still rules the running queue) · supervisor: KAS-supervisor-Sofia · start: HEAD at GO
Phase budget: 5 pts
Round limit: 2
Model: sonnet. CPU only, no GPU, no Ollama, no paid API. The user's words, 2026-11-30 via the owner: "generalize code so any other project can use KAS tooling to assimilate and manage their own corpus by themselves"; PLAN.md v05 step 7 (c): a re-run with 5 new files processes exactly those 5.

## Goal

`python kas/kas.py --project <P> import <src> [--kind files|mail]` brings a folder of files or e-mail (`.eml` files, `.mbox`) into the project's own corpus: content-addressed copy in `P/repo`, registered rows in `P/kas.db` with text where it can be read, duplicates found by SHA-256, and a re-run that touches only new or changed inputs. Describe/embed of those rows is plan 03.

## Done when

- a test fixture of 20 inputs (12 files: txt, md, csv, docx, xlsx, pptx, pdf, a duplicate of one txt, 2 media files; plus 8 messages: 5 `.eml`, one `.mbox` with 3 messages, 2 of them with attachments) imported into a temp project gives: 20 inputs counted, 19 unique + 1 `dup`, every text type has non-empty text (pdf via `pdftotext` when present, else `text=null` and a `pdf_no_text` count), media files registered with no text, 8 messages with sender, recipients, date, subject and body, attachments stored as items linked to their message
- re-running the same import prints `new=0 changed=0 same=20 dup=1`; adding 5 new files prints `new=5` and only those 5 rows become `fetched` (test counts rows by status)
- an attachment whose bytes equal an existing file is a `dup`, not a new copy (test)
- `tests/test_importer.py` passes; full `python -m pytest tests -q` passes with 68 + the new tests
- `docs/USING-KAS.md` gets an "Import files and mail" section (≤ 40 lines)

## Must not

- touch the running queue, `gpu.lock`, `gpu-queue.*`, Ollama, `C:\KAS-Corpus\learning\**` or `C:\KAS-Corpus\Smart-Leiloes\**` (tests use a temp folder only)
- edit existing `kas/*.py` or `tests/*.py` except `kas/kas.py` (add the `import` command) and `tests/test_kas_cli.py` (its test for it); migrate-Maya patches path literals at ~07:00, so pull before you commit
- open `C:\KAS-Corpus\Infonova\**` or any other project's files; real mail only from a folder the user names later, never searched for
- add a pip dependency (stdlib only; `pdftotext` is an optional external tool found on PATH, absence handled)
- delete, skip or weaken a test, widen a limit, or re-record a baseline
- write outside `## Scope`
- `git reset`, `git add -A`, a bare `git commit` or a force push (always `git commit -m "..." -- <paths>`, then `git pull --rebase --autostash` and push)

## Scope

- `kas/importer.py` (new), `tests/test_importer.py` (new), `tests/fixtures/import/**` (new, small synthetic files only, ≤ 1 MB total)
- `kas/kas.py` (the `import` command), `tests/test_kas_cli.py` (its test)
- `docs/USING-KAS.md` (the "Import files and mail" section only)
- shared: `.planning/handoff/gpu-Gaia.md` (the "Step 7" part)

## Plans

- 02 importer: files + mail + incremental (this brief) [size: medium], while the step 5 queue runs on its own; the queue comes first: stop step 7 work at once for any queue event

## Decided before launch

- Design as in your handoff note (9b21267): repo path `P/repo/<sha2>/<sha>.<ext>`, register through `assimilate.register_files`, mail through stdlib `email`/`mailbox`, incremental keys (source_key, path)+sha and (mailbox, message_id).
- PDF: `pdftotext` (on DCS4 PATH: `/mingw64/bin/pdftotext`) via subprocess with a 60 s timeout; if missing or failing, register with `text=null` and count it. No GTM venv for this.
- Attachments: items (searchable), with the parent message's id in `extra`; bytes stored once by SHA-256.
- The per-project describe prompt hook goes to plan 03 (describe_course.py change, then owned by this lane).

## Open questions

none

## Handoff

`.planning/handoff/gpu-Gaia.md`: "Step 7 plan 02" under Next with its state; keep the `Now:` line about the queue while the queue runs.

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-12-01 01:25 | Claude (KAS-supervisor-Sofia) | Plan 02: importer for files + mail, incremental; plan 01 done fe2f0e6 |
| v01 | 2026-12-01 01:05 | Claude (KAS-supervisor-Sofia) | Step 7 plan 01: kas.py --project entry, per-project layout, new files only |
