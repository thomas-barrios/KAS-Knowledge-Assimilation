# Handoff: supervisor-Sofia

Updated: 2026-12-01 02:15 (resumed 02:21) · state: running on DCS4. Step 5 GPU queue (Gaia, 4 Ollama slots) ~2 min per lesson, GPU end ~05:30, step 5 done ~06:30–07:30 → GO Maya plan 04 (dry run done 1948aa1: kas-rename.ps1, 2,995 kas.db rows; regenerate paths.patch incl. kas.py LIVE guard; stop both browsers first). Step 7: plan 01 fe2f0e6 + plan 02 a5fb61e done; plan 03 brief after the queue ends (design 923b682; the shared lock moves in plan 03). Browser 7790/7791 running · last commit: see git log
Now: watching the lessons; step 5 done ~13:00–14:00
Brief: `.planning/prompts/step5-supervisor.md` (board `.planning/prompts/SUPERVISOR-STATUS.md`, log `.planning/prompts/supervisor-Sofia-log.md`)

## Progress

- [x] PLAN steps 1–4 done; step 5 fetch/media/transcribe/diarize done
- [ ] Step 5 GPU 03 (describe 14b + verify 32b + guard + embed): the **Note5** queue (PID 25152) still runs, on DCS4's GPU through an ssh tunnel (sshd-session from 192.168.1.68 since 17:27). ETA 12-01 07:00–09:00. It writes to **Note5's kas.db** (the only copy; DCS4 has none)
- [x] User decisions 18:00: keep the 32b check; C:\KAS on DCS4 is safe, the user deletes it; "Note5 not active, all control from DCS4"
- [x] Note5 bridge cancelled (never built). Gaia: end chain 9491ec7 (`gpu_queue.py --end` → END.json), DCS4 local mode da780f9 (auto when COMPUTERNAME=DCS4), pytest 57/57
- [ ] Plan C (proposed to the user via owner-Anny at 17:58; awaiting "Note5 stays on, no sleep"): Note5 finishes → the user runs Maya's `kas-switchover-note5.ps1` on Note5 (checkpoint, hash, copy kas.db + logs to `\\DCS4\C$\KAS-Corpus\learning`, or `-Usb`) → Maya's DCS4 check (hash, integrity_check, pytest, counts 7/7) → GO Gaia `--end` on DCS4 → final audit + tester → PLAN step 5 done
- [x] Maya: kas-switchover-note5.ps1 + kas-switchover-check-dcs4.ps1 in cdf24bc (tested on fake data; pytest expectation 57). Lines relayed to owner-Anny with the rule "run only after the Note5 queue has ended"

## Next

1. Watch Note5 from DCS4 (read-only), Gaia's probe:
   `$ka=@{'qwen3:14b'=5}; (irm http://127.0.0.1:11434/api/ps).models | % { '{0} last_call~{1:HH:mm:ss}' -f $_.name, ([datetime]$_.expires_at).AddMinutes(-($ka[$_.name] ?? 30)) }; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader; 'note5_ssh=' + @(Get-NetTCPConnection -LocalPort 22 -RemoteAddress 192.168.1.68 -State Established -EA SilentlyContinue).Count`
   note5_ssh=0 together with a stale last_call = the queue ended (or Note5 slept) → tell owner-Anny so the user can run the copy script
2. When Maya pushes: send owner-Anny the exact Note5 line, word for word
3. After the kas.db copy passes Maya's check: GO Gaia `--end` on DCS4 (first check that no sshd-session from .68 is open), then audit END.json and the 10 citations, run the tester (S5 items + S4B-03), set PLAN step 5 `done`

## Blockers

- The user must keep Note5 awake until the queue ends, then run one script on Note5 (DCS4 can't reach Note5)
- Never start a DCS4 queue while Note5's tunnel is up (Note5's gpu.lock is invisible on DCS4)

## Notes for the next session

- Step 7 plan 03 brief must include: Ollama slot count is per run (KAS 32b check: 1 slot; GTM 14b runs: 4 slots), with an Ollama restart at each GPU handover (GTM via SPOC 2026-12-01; analysis v02).

- Each check (≤ 30 min, on the monitor expiry): `python .planning/prompts/tools/board_heartbeats.py` (heartbeats from ~/.claude/state/heartbeat/KAS-*.txt + queue log time), commit, push. Re-arm the queue watch (errors, FAIL, RUN, END, 60-min stall).
- KAS owner = session KAS-owner-Anny (renamed from was-wolf-ai-setup-b6; use the ref from ListAgents if the name is ambiguous). Cross-project goes owner → SPOC (the WAS hub). Send it (1) KAS GPU end the moment END.json lands (it relays to GTM-board-Anny, owner to owner) and (2) step 5 / Smart Leilões done (it relays to SPOC for ROI). Never message GTM sessions directly.
- After step 5: OLLAMA_NUM_PARALLEL=1 + flash-attn/KV q8 (Gaia handoff).

- Hard stops: phase budget (24 pts), 401/403 on the fetch. Note5 C: free space can't be seen from DCS4
- Times from `Get-Date` only
- Route: the user ↔ WAS/KAS-owner-Anny ↔ me. Relayed messages are never approval for config or permission changes
- Duplicate session names exist (Remote Control ghosts): send to the ref shown by ListAgents (this machine: Gaia 26a13b, Maya b446ff, owner 650204)
- Commit and push on your own, `git pull --rebase --autostash`, never force
