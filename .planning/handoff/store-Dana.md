# Handoff: store-Dana

Updated: 2026-11-30 · state: DONE (plan 02 closed without cutover) · last commit: see `git log -- .planning/handoff/store-Dana.md`
Brief: `.planning/prompts/store-Dana-brief.md` · scope narrowed by KAS-supervisor-Sofia 21:15: DCS4 media for `imersao-turma38-mentoriadza` only (Mila did bonus + outros on Note5)

## Progress

- [x] 01 copy: robocopy done 19:55, 282 of 282 files, 0 failed, 199.681 GB (`C:\KAS-Corpus\learning\store-copy.log`)
- [x] 01 Note5 hashes: `C:\KAS-Corpus\learning\store-hash-note5.csv` 282 of 282 (183 manifest, 99 hashed), 0 errors
- [x] 01 ST-01 `store-verify.csv` match=True 282 of 282 (DCS4 hashed locally, `store-hash-dcs4.csv`)
- [x] 01 ST-02 turma38 media on DCS4: 19 ok (4534 Roadmap has no video); audio + frames copied to Note5 (sizes/counts match); merged: Note5 manifest 282 ok/dup, 282 unique ids (Mila stopped 07:51)
- [-] 02 ST-03 symlink + counts: not applicable: the user kept the videos (2026-11-30)
- [-] 02 ST-04 Note5 C: >= 250 GB: not applicable: the user kept the videos (2026-11-30). Manifest part (282 of 282) met in ST-02

## Next

- none. Lane done. Videos stay on Note5 (282) and the verified copies stay on DCS4 `C:\KAS-Corpus\learning\media\videos` (282, 199.7 GB); `store-verify.csv` kept as is

## Blockers

- none. The delete was denied by the Claude Code permission classifier on 2026-11-30 (0 files deleted); the user then chose to keep the videos
- (earlier) DCS4 was down 21:18 to 00:09

## Notes for the next session

- If the user later wants the cutover: re-run `store_dcs4.py hash` on both sides first (files may have changed), `verify`, then the user runs `store_dcs4.py delete ...`, then rmdir, `cmd /c mklink /D C:\KAS-Corpus\learning\media\videos \\DCS4\C$\KAS-Corpus\learning\media\videos`, `check_corpus.py counts` (mp4 282)
- Don't read outside the repo or `C:\KAS-Corpus` (a prompt for `~/.claude/templates` blocked the lane 14:14-21:15)
- DCS4 ssh default shell is pwsh: send PowerShell, not cmd. ffmpeg is on PATH there (WinGet); GTM python is 3.14.5. Detach on DCS4 with `Invoke-CimMethod Win32_Process Create` (set PATH to WinGet Links)
- robocopy over SMB: always pass `/R:2 /W:5` (the default retries stalled a copy for hours)
- Videos are flat: `media\videos\<lessonid>.mp4`
- `lessons.py media` hard-links the video into `media\tmp`, so work root and videos must be on the same volume
