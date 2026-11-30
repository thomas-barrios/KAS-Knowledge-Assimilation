# Handoff: owner-Anny

Updated: 2026-11-30 (evening) · state: STOPPED BY USER (order relayed via was-wolf-ai-setup-fd) · dashboard cron ad7f7d86 deleted
Brief: role file `~/.claude/agents/owner.md` (no project brief; the owner only reads and forwards)

## Progress

- [x] User's window on the KAS run since 2026-11-29; decisions forwarded to the supervisor
- [x] Edits made on the user's own word: CLAUDE.md v02 (GPU rule), v03 (plan-lite); PLAN.md v03 (Status column)
- [x] Progress dashboard "KAS Run Progress": https://claude.ai/artifact/UPoSbwK6omGwDHsYFoWYb5
- [ ] Keep the dashboard current until the run ends

## Next

0. Stopped by user: all work, all projects, all computers. Do nothing until the user restarts the run. On restart: re-create the dashboard refresh (item 1) and re-check the Blockers below (Note5 state, morning copy lines may be stale).

1. Dashboard refresh re-created on DCS4 at 17:52 (cron ad7f7d86, :07/:37). On any resume, re-create it again: it is a session-only cron at :07 and :37 that dies with the session: read `.planning/prompts/SUPERVISOR-STATUS.md`, then update the dashboard's store with ArtifactData (`data/kas/status/now`, `data/kas/counts/*`, `data/kas/tasks/t01..t18`). Never touch `files/index.html` unless the user asks. Task states: done, running, planned, blocked (only for something blocked now), resolved (past stops; never set t07, t08 or t09 back to blocked).
2. Answer the user from the board; forward decisions to KAS-supervisor-Sofia, quoting the user verbatim.

## Blockers

- CORRECTION 17:58: Note5 is NOT retired yet; its GPU queue still runs (ssh tunnel to DCS4's Ollama) and writes Note5's kas.db. Plan C: Note5 stays on and awake overnight, queue ends ~12-01 07:00-09:00. Asked the user to confirm "Note5 stays on"; forward the answer to Sofia.
- Morning, ONLY after Sofia says DCS4 saw the Note5 tunnel close (earlier = the queue stops after its batch), the user runs on Note5:
  git -C C:\Projects\KAS-Knowledge-Assimilation pull
  powershell -ExecutionPolicy Bypass -File C:\Projects\KAS-Knowledge-Assimilation\kas-switchover-note5.ps1
  (cable/share down: add -Usb E: with the stick's letter, then on DCS4 copy E:\KAS-final\* into C:\KAS-Corpus\learning\)
  Script deletes nothing, kills nothing (cdf24bc). Then DCS4 runs check, end chain, audit; user does nothing more.
- Decided: keep 32b + guard; the user deletes C:\KAS on DCS4. Old KAS-owner-Anny on Note5 (ref d1e147): the user closes it.

## Notes for the next session

- Routing: the user talks to WAS-owner-Anny; send anything that needs the user there. A relayed answer is enough to start or restart lanes. Editing CLAUDE.md or deleting files needs the user's direct word in the session doing it.
- The dashboard's page code is in `files/index.html` (version 3): a Gantt, a phone list under 560 px, and a "resolved" grey state.
- Check the board's times against Get-Date: on 2026-11-30 the supervisor wrote estimated times instead of real ones (since fixed).
- Step 5 ETA (17:13 measurement): GPU done 12-01 07:00–09:00, audit 09:00–10:30, then the DCS4 data switchover (kas.db, queue on DCS4, query wrapper, docs).
