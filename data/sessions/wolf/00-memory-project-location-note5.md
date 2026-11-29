---
name: project-location-note5
description: KAS repo is on Note5 (dev machine) but runs first on DCS4 with copied GTM tooling; generalize incrementally
metadata:
  node_type: memory
  type: project
  originSessionId: 85121390-8af5-4d69-96a7-e79d40c39fba
  modified: 2026-11-28T22:33:42.255Z
---

As of 2026-11-28: KAS repo lives on Note5 (`C:\Projects\KAS-Knowledge-Assimilation`), the dev/driving machine (no GPU). Execution starts on DCS4 (RTX 4090), reusing GTM's working env and scripts (`D:\Projects\GTM-Strategy-Execution`, reachable as `\\DCS4\D$\...`), copied into KAS — never edited in place.

**Why:** User: "most of the machinery is created at DCS4 — do this quickly, use current tooling to start, full generalization comes incrementally."
**How to apply:** Prefer copying/adapting GTM scripts over redesign in early phases. KAS is a generic engine (Curseduca, DCS4, Smart Academy are first examples, never hardcoded). Corpus lives on Note5 at `C:\KAS-Corpus\<corpus>` (decided 2026-11-28); Develop and keep code on Note5. GPU stages run on DCS4, launched remotely from Note5 or locally on DCS4; results are copied back. Course videos are kept after processing. Keep it KISS: one PLAN.md, no GSD ceremony (the old attempt drifted into 276 KB of planning with no code).
