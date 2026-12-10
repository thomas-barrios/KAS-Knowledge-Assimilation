# KAS - Knowledge Assimilation

Turns courses, files, e-mail and recordings into a searchable, labeled, citable corpus: one SQLite database (`kas.db`) per project, with transcripts, LLM-extracted facts (`{text, lesson, t}`) and embeddings, so a query returns facts with a source and a timestamp.

First corpus: the SmartLeilões (Smart Academy) auction course, `C:\KAS-Corpus\ROI-Investments\Smart-Leiloes` (282 lessons, 199.7 GB of video).

## How it works

```
fetch / import  ->  media (audio, keyframes)  ->  transcribe (Whisper large-v3)  ->  diarize
      ->  register (kas.db, SHA-256 dedup)  ->  describe (Ollama, per-project prompt)  ->  embed  ->  query
```

*   **Fetch**: `kas/curseduca.py` downloads a course from the user's courses page (token read from a secrets file, never printed or logged).
*   **Import**: `kas/importer.py` takes a folder of files and `.eml`/`.mbox` mail; text from txt, md, csv, json, html, docx, xlsx, pptx and pdf (via `pdftotext`).
*   **Process**: `assimilate.py`, `transcribe.py`, `diarize.py`, `describe_course.py`, `embed.py`. GPU stages go through the shared queue (`gpu_queue.py`, `gpu.lock`, one heavy job at a time).
*   **Browse**: `kas/browse.py`, a read-only, loopback-only web page over any SQLite index.

## Quick start

Run from the repo root with the project venv (deps in `kas-requirements.txt`):

```
.venv\Scripts\python.exe kas\kas.py --project MyProject init
.venv\Scripts\python.exe kas\kas.py --project MyProject import D:\some\folder
.venv\Scripts\python.exe kas\kas.py --project MyProject assimilate
.venv\Scripts\python.exe kas\kas.py --project MyProject describe
.venv\Scripts\python.exe kas\kas.py --project MyProject embed
.venv\Scripts\python.exe kas\kas.py --project MyProject query "desocupação"
.venv\Scripts\python.exe kas\kas.py --project MyProject status
```

The corpus lives at `C:\KAS-Corpus\<project>` or `C:\KAS-Corpus\<company>\<project>` (`kas.db`, `raw\`, `media\`, `lessons\`, `repo\`). Full how-to: [docs/USING-KAS.md](docs/USING-KAS.md).

Tests: `.venv\Scripts\python.exe -m pytest tests`. Corpus check: `kas\check_corpus.py counts --strict`.

## Layout

| Path | Contents |
| --- | --- |
| `kas/` | All code (single entry `kas.py`) |
| `tests/` | pytest suite |
| `docs/` | How-to for other projects |
| `PLAN.md` | The plan, steps and status (plan-lite) |
| `CLAUDE.md` | Project rules for Claude sessions |
| `kas-*.ps1` | Ops scripts (sync, switchover, rename, Ollama restart) |

## Where it runs

DCS4 is production (code `D:\Projects\KAS-Knowledge-Assimilation`, corpus and videos in `C:\KAS-Corpus`); Note5 is the development and interface machine. `kas.db` stays on DCS4's local disk, never on a network share. DCS4's 4090 is shared with GTM, so heavy jobs queue under `gpu.lock`.

## Rules

*   GTM code, venvs, models and runs are read-only; KAS copies, never edits.
*   Whisper large-v3, never turbo; never force the language.
*   Dedup by SHA-256 before labeling.
*   Only courses the user's courses page shows; never log tokens or ask for a password.
*   Paid API jobs: estimate, cap and user approval first.
*   Long runs (> ~10 min) are started detached, with a log.

Status and next steps: see [PLAN.md](PLAN.md) (step 7, corpus per project, is open).

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v02 | 2026-12-10 16:27 | Claude | Corpus under C:\KAS-Corpus\ROI-Investments, no D: junction; company layout; 16:30 folder renamed ROI-Investments |
| v01 | 2026-12-09 | Claude | New: project README |