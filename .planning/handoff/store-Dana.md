# Handoff: store-Dana

Updated: 2026-11-29 21:20 · state: running (plan 01) · last commit: 1c4d24a (none by this lane yet)
Brief: `.planning/prompts/store-Dana-brief.md` · scope narrowed by KAS-supervisor-Sofia 21:15: DCS4 media for `imersao-turma38-mentoriadza` only (Mila does bonus + outros on Note5)

## Progress

- [x] 01 copy: robocopy done 19:55, 282 of 282 files, 0 failed, 199.681 GB (`C:\KAS-Corpus\learning\store-copy.log`)
- [x] 01 Note5 hashes: `C:\KAS-Corpus\learning\store-hash-note5.csv` 282 of 282 (183 manifest, 99 hashed), 0 errors
- [x] 01 ST-01 `store-verify.csv` match=True 282 of 282 (DCS4 hashed locally, `store-hash-dcs4.csv`)
- [x] 01 ST-02 turma38 media on DCS4: 19 ok (4534 Roadmap has no video); audio + frames copied to Note5 (sizes/counts match); merged: Note5 manifest 282 ok/dup, 282 unique ids (Mila stopped 07:51)
- [ ] 02 cutover: only on KAS-supervisor-Sofia's go. No deletes before that

## Next

1. Hash verify: Note5 sha from manifest where present, else `Get-FileHash` on Note5; DCS4 hashes locally via `ssh dcs4`
2. turma38 media on DCS4 (copy `kas/*.py` to `C:\KAS-Corpus\code`, lesson.json to DCS4 raw, `KAS_CORPUS=C:\KAS-Corpus\learning`, scratch `KAS_DB`, GTM python read-only)
3. Wait for cutover go

## Blockers

- 2026-11-30: cutover step (3) delete was DENIED by the Claude Code permission classifier (destructive action). 0 files deleted, 282 still on Note5. Needs the user, not a peer: either run it themselves (`! python kas/store_dcs4.py delete C:\KAS-Corpus\learning\store-verify.csv C:\KAS-Corpus\learning\media\videos C:\KAS-Corpus\learning\store-deletes.log`) or add a permission rule. After that: remove empty folder, `cmd /c mklink /D C:\KAS-Corpus\learning\media\videos \\DCS4\C$\KAS-Corpus\learning\media\videos`, `check_corpus.py counts` (mp4 282)
- (earlier) DCS4 was down 21:18 to 00:09

## Notes for the next session

- Don't read outside the repo or `C:\KAS-Corpus` (a prompt for `~/.claude/templates` blocked the lane 14:14-21:15)
- DCS4 ssh default shell is pwsh: send PowerShell, not cmd. ffmpeg is on PATH there (WinGet); GTM python is 3.14.5
- Mila's media loop was PID 23972 at 14:10 (brief says 18184)
- Videos are flat: `media\videos\<lessonid>.mp4`
- `lessons.py media` hard-links the video into `media\tmp`, so work root and videos must be on the same DCS4 volume (C:)
