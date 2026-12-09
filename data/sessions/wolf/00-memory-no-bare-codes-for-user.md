---
name: no-bare-codes-for-user
description: "Every item shown to the user carries a short name after its code (KAS-5-ollama-1-slot), never a bare code+number"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 7a792ac3-4cf5-410f-905f-c91ae635e862
  modified: 2026-12-01T13:58:54.043Z
---

Every item that reaches the user (board "Needs the user", decisions, messages to the owner, lane briefs) carries a short readable name after its code: `KAS-5-ollama-1-slot`, `PLAN-5-full-course`, `PHASE-3-…`. Never "KAS 5" alone.

**Why:** user rule 2026-12-01 via SPOC: "NOTHING GETS TO THE USER IN CODE + NUMBER ONLY ANYMORE".

**How to apply:** keep the fixed id (never renumber) and append `-<2-4 word slug>`; apply in board items, decision notes, owner messages and briefs.

Decision format (user, 2026-12-01): `KAS-Decision<N>-<short-name>: <case, very brief>`, then `a (recommended): what it does, pros/cons`, `b: …`. Mark URGENT only if waiting would compromise objectives, change course or waste resources. Keep the current numbering.
