# Handoff: monitor-Nina

Updated: 2026-12-01 14:25 · state: **running** on DCS4 (ScheduleWakeup tick; the machine's only monitor) · last commit: see git log for this file
Now: watching usage every 30 min (to Fri 16:00), all ok

Brief: `.planning/prompts/monitor-Nina-brief.md` · role: `~/.claude/agents/monitor.md` · parent: KAS-supervisor-Sofia

## Status

Usage watch running on DCS4 as a ScheduleWakeup loop. Last tick 2026-12-01 14:19: level **ok** (5h 20 %, next 5h reset 17:20; 7d 75 %, resets 2026-12-04 16:00). Paused list: empty. Next tick 14:35.

## Done

- [x] Watch started 2026-11-29 on Note5; moved to DCS4 2026-11-30 17:50.
- [x] 2026-11-30 18:04 stopped on a stop-all order; 18:59 resumed on the user's resume order.
- [x] Heartbeat file added on KAS-supervisor-Sofia's request: `C:\Users\Wolf\.claude\state\heartbeat\KAS-monitor-Nina.txt`, one line per tick.
- [x] 2026-12-01 night: user thresholds (save 95 %, stop 98 %) applied; save sent 00:59, stop sent 02:15, resume sent 02:22 after the 5h reset. All logged in `.claude/usage-watch.log`.

## Next

1. Keep ticking. Tick = `node ~/.claude/hooks/usage-check.js --fresh --json` in the foreground (check its `at` is current; exit ≠ 0 is normal at warn), act per the rules below, overwrite the heartbeat file with `<YYYY-MM-DD HH:MM> <level> 5h <x>% 7d <y>%`, then `ScheduleWakeup` with the same tick prompt.
2. After a /compact or restart: check `ListAgents` shows no other live monitor, then tick with last level = ok.

## Blockers

- none

## Notes for the next session

- **5h thresholds (user's standing word via SPOC and KAS-owner-Anny, until the user changes them):** no save or idle signal before 95 %; at ≥ 95 % ask every live KAS-* session to save + commit + push and keep working; at ≥ 98 % ask them to stop (finish tool call, handoff, commit + push, idle), put them on the paused list, wake just after the 5h reset and send the resume message (go on from your handoff Next step, no human go needed).
- **7d window:** normal thresholds (warn 80 %, stop 99 %). At 75 % on 2026-12-01 14:19.
- **Tick spacing:** 1800 s until Fri 2026-12-04 16:00 (WAS-Decision13-pace-to-friday, user via SPOC), 900 s after; 300 s once 5h > 88 % or 7d ≥ 78 %; 180 s once 5h ≥ 97 % or rising fast.
- **Context cap (WAS-Decision11-context-cap):** every session compacts at 150k tokens; this one included (update handoff, ask KAS-supervisor-Sofia to commit, user types /compact). Model: sonnet (WAS-Decision12).
- **Who to notify:** live KAS-* sessions only (now KAS-supervisor-Sofia [3c2fe4], KAS-gpu-Gaia [26a13b], KAS-owner-Anny [e4ecbc], KAS-migrate-Maya [b446ff]); KAS-owner-Anny relays every signal to SPOC for the other projects. Never message yourself, never at ok, never repeat within one level.
- On a level change: log a line in `.claude/usage-watch.log`, update the "Now:" line above (≤ 60 chars), and ask KAS-supervisor-Sofia to commit this file (this lane's brief forbids `git`).
- Three `unknown` levels in a row → tell KAS-supervisor-Sofia.
