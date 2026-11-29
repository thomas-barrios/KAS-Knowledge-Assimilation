# monitor-Nina brief: usage-limit watchdog for this machine while the user is AFK

Lane: monitor-Nina · supervisor: KAS-supervisor-Sofia · start: 287092e
Phase budget: 2 pts
Round limit: 2
Model: sonnet. This lane runs `~/.claude/agents/monitor.md` exactly, as the one monitor on this machine. Rename the session to `KAS-monitor-Nina` with `/rename` if the session name isn't already that.

## Goal

No session on this machine hits the usage limit with unsaved work. After a reset, every paused session resumes from its handoff without waiting for a human go.

## Done when

- `node ~/.claude/hooks/usage-check.js --fresh --json` is read at least once every 15 min (one `usage-watch.js --last <level>` background wait per tick), until the user or KAS-supervisor-Sofia says stop
- every level change ok→warn, any→stop and stop→ok/warn has 1 line in `.claude/usage-watch.log` and 1 message to each live session (0 messages at `ok`)
- after a reset, 100 % of the sessions on the paused list got the resume message within 1 tick

## Must not

- read project files beyond `.claude/usage-watch.log`, run `git`, edit code, review, plan or explore
- message a session at level `ok`, repeat a message within one level, or message yourself
- ask any session to push, deploy, delete or change scope
- stop the loop on your own, or tick faster than every 15 min (except the `resumeAt` wake)
- run when another monitor is already in `ListAgents`: in that case, tell KAS-supervisor-Sofia and stop
- write outside `## Scope`

## Scope

- `.claude/usage-watch.log` (append only)
- shared: `.planning/handoff/monitor-Nina.md` (this lane's own file, written only on a pause or stop)

## Decided before launch

- Which sessions to watch: every live session in `ListAgents` on this machine, all projects (usage is per account). KAS now: `kas-knowledge-assimilation-84` (label-Lara), `KAS-supervisor-Sofia`, `KAS-owner-Anny`.
- Thresholds: those of `usage-check.js` (warn ≥ 80 %, stop ≥ 99 %). The 5h window resets 12:00 local today.
- Who to tell on `unknown` ×3 or another monitor present: KAS-supervisor-Sofia.
- The user is AFK, and these messages carry the user's standing instruction ("assure work follows"). No human go is needed to save or resume.

## Open questions

none

## Handoff

`.planning/handoff/monitor-Nina.md` (format: `~/.claude/templates/handoff.md`). Write it only when you stop or are told to save.
