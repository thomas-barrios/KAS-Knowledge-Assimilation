# Handoff: store-Dana

Updated: 2026-11-29 21:20 · state: running (plan 01) · last commit: 1c4d24a (none by this lane yet)
Brief: `.planning/prompts/store-Dana-brief.md` · scope narrowed by KAS-supervisor-Sofia 21:15: DCS4 media for `imersao-turma38-mentoriadza` only (Mila does bonus + outros on Note5)

## Progress

- [x] 01 copy: robocopy done 19:55, 282 of 282 files, 0 failed, 199.681 GB (`C:\KAS-Corpus\learning\store-copy.log`)
- [x] 01 Note5 hashes: `C:\KAS-Corpus\learning\store-hash-note5.csv` 282 of 282 (183 manifest, 99 hashed), 0 errors
- [x] 01 ST-01 `store-verify.csv` match=True 282 of 282 (DCS4 hashed locally, `store-hash-dcs4.csv`)
- [ ] 01 ST-02 turma38 media on DCS4 running: cmd PID 16776, 20 lessons, log `C:\KAS-Corpus\learning\store-media-turma38.log`, rows in DCS4 `C:\KAS-Corpus\learning\media\manifest.jsonl` (2 of 20 at ~00:30). Then copy DCS4 `media\audio` + `media\frames` new files to Note5; `store_dcs4.py merge` into the Note5 manifest only after Mila stops
- [ ] 02 cutover: only on KAS-supervisor-Sofia's go. No deletes before that

## Next

1. Hash verify: Note5 sha from manifest where present, else `Get-FileHash` on Note5; DCS4 hashes locally via `ssh dcs4`
2. turma38 media on DCS4 (copy `kas/*.py` to `C:\KAS-Corpus\code`, lesson.json to DCS4 raw, `KAS_CORPUS=C:\KAS-Corpus\learning`, scratch `KAS_DB`, GTM python read-only)
3. Wait for cutover go

## Blockers

- none (DCS4 was down 21:18 to 00:09)

## Notes for the next session

- Don't read outside the repo or `C:\KAS-Corpus` (a prompt for `~/.claude/templates` blocked the lane 14:14-21:15)
- DCS4 ssh default shell is pwsh: send PowerShell, not cmd. ffmpeg is on PATH there (WinGet); GTM python is 3.14.5
- Mila's media loop was PID 23972 at 14:10 (brief says 18184)
- Videos are flat: `media\videos\<lessonid>.mp4`
- `lessons.py media` hard-links the video into `media\tmp`, so work root and videos must be on the same DCS4 volume (C:)
