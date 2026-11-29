# Handoff: cc-Clara

Updated: 2026-11-29 10:18 · state: running (2 detached jobs) · last commit: 264cce8 feat: step 3 pipeline
Brief: none (attended session `kas-knowledge-assimilation-60`, steps from `PLAN.md`). That session is CLOSED;
Supervisor-Sofia owns the run. The user resumes or starts a worker lane from this file.

## Progress

- [x] Step 1 Copy: GTM tools in `kas/` (paths only, via `kas/config.py`), empty `C:\KAS-Corpus\learning\kas.db` (42fbeb2)
- [x] Step 2 Fetch: `kas/curseduca.py`; Module 01 (6 lessons) downloaded with `lesson.json` (42fbeb2)
- [ ] Step 5 (pulled forward, user asked): full fetch, 285 lessons in 5 courses — running, 125/285 at 10:13, 46 GB
- [ ] Step 3 Process Module 01: audio + keyframes done; transcription waiting for DCS4 GPU idle (264cce8)
- [ ] Step 4 Label + embed: not started

## Running jobs (detached, Note5)

| Job | PID | Log | Ends with |
| --- | --- | --- | --- |
| Fetch all courses (pwsh loop over 5 slugs) | 17244 | `C:\KAS-Corpus\learning\fetch-all.log` | `ALL DONE`; `EXIT n on <slug>` if a slug stops |
| `lessons.py transcribe-dcs4` | 23192 | `C:\KAS-Corpus\learning\transcribe-dcs4.log` | `wrote N lesson.md` |

transcribe-dcs4 polls DCS4 GPU every 60 s; starts after 5 checks at <= 10 % (GTM Ollama kept it 70-100 % all morning).
Then: transcribe.py on DCS4 (`D:\KAS-Work\learning`, GTM venv-whisper read-only) -> copy back -> register.py -> lesson.md.

## Next

1. When fetch ends: cross-check per slug `tree.json` lesson count vs `lesson.json` files vs `media\videos\*.mp4`; grep `FAILED` and rerun `python kas/curseduca.py fetch <slug>` (it skips done lessons).
2. When transcribe-dcs4 ends: `python kas/lessons.py search "<phrase heard in lesson 1.1>"` must print `@mm:ss` (step 3 done-when). Open one `lessons\modulos-mentoria-dza\362\*.md` to check frames sit at timestamps.
3. Then `lessons.py media` for all courses, transcribe-dcs4 again (immersions need `diarize.py` on DCS4 too).

## Blockers

- DCS4 GPU busy with GTM (Ollama). Rule: heavy GPU only when GTM idle. Nobody must act; the job waits.

## Notes for the next session

- Token: `C:\KAS-Corpus\secrets\curseduca.json` (token + api_key + portal cookies). Never print it. On 401/403 fetch stops: the user re-copies it with the one-liner in `curseduca.py` docstring (DevTools console of the portal tab, context "top"), then the session writes the clipboard to the file without echoing.
- Download URLs carry the api_key: `curseduca.safe()` strips query strings; never print raw request errors. A leak happened once (09:23 log line) and was scrubbed; `data/sessions/.redact` holds the marker for it.
- HTTP 409 on download = platform preparing the 720p copy; script retries 15 x 60 s. Downloads are 720p re-encodes (smaller than `video.size`); checked by Content-Length + ffprobe duration.
- Allowlist = `clas.curseduca.pro/showcases/1` (the courses page) + `EXTRA_MODULES` (4 hidden bonus modules, user-approved 2026-11-29). Lesson tree = Next.js flight payload of `/m/lessons/<slug>` (needs the cookies).
- `ssh dcs4` (lowercase alias) works; remote shell is PowerShell. `\\DCS4\D$\KAS-Work` = `D:\KAS-Work`.
- `takeout_audio.encode()` deletes its input: `lessons.py media` passes a hard link. `frames_repo.py` deletes frame folders after repo copy: not used yet (lesson.md links `media\frames`).
- Bonus module 428 "Tópicos Especiais" is on the courses page but has no lessons.
