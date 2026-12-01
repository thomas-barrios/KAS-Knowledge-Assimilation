# Index value for the simulated interviews: half the evidence exists only because the meetings were transcribed and indexed

2026-12-01 · by Claude (KAS-supervisor-Sofia) · sources: the GTM files handed to KAS in `C:\KAS-Corpus\Infonova\_index\KAS-7-input\` (interview-notes-SIMULATED.md v3, interviews-SIMULATED-README.md v05, cited-ids-all.txt 183 rows, cited-ids-distinct.txt 53 rows) and read-only queries on `infonova-index.db` (11.44 GB). Item KAS-7-index-value-analysis. First write-up on this topic.

> **Conclusion:** The 72 simulated answers rest on 53 distinct sources (183 citations) out of ~3.4 million indexed rows (0.002 %), and they read 35 MB of the 207.8 GB stored corpus (0.02 %). The share used is tiny, but it isn't replaceable: 52 % of the citations (95 of 183) come from 16 meeting transcripts that exist only because the recordings were transcribed and indexed. Without the index and corpus, the interviews would keep roughly the mail half of their client voice, at several times the manual effort.

## Headline

- **Q3, how much was used: 53 distinct sources of ~3.4 M rows (0.002 %): 35 mails of 785,760 (0.004 %), 16 transcripts of 1,804 (0.9 %), 2 documents of ~2.6 M items.** Bytes read: 35.3 MB of 207.8 GB stored (0.02 %): mail 29.6 MB (with attachments), documents 4.9 MB, transcripts 0.8 MB.
- **Q3, where the evidence came from: of 183 citations, 95 transcripts (52 %), 63 mail (34 %), 25 documents (14 %)**: 25 of the 183 point to one workbook, Gov Infonova.xlsx (`item:149417`), which is Infonova's own log and never client voice.
- **Q1, what the index gave: 61 of 72 answers carry client voice, 3 Infonova view only, 8 no evidence** (README counts). There are 123 labelled verbatim quotes. Client voice from meetings, for Nissin (6 transcripts), e-Deploy (2), Abecom (1), Ribeiro Caram (3) and Copyline (1), comes only from the transcripts.
- **Q1, without the index:** the 16 transcripts don't exist as text: the recordings sit in a YouTube/SharePoint archive with no transcript and no speaker split. About half the citations would go, and with them most of the meeting voice. The mail and the two documents could still be found in M365/SharePoint, but by hand. The README's v1 shows the cost of thin evidence: answers resting only on Infonova's side fell from about half (v1) to 3 of 72 (v2), once client mail and transcripts were searched systematically.
- **Q2, other paths:** real interviews give the best quality (actual client voice, current views) but cost weeks and the clients' time. M365/Outlook search reproduces the mail third at hours of manual work, with no transcripts. Asking the account managers gives memory, not evidence. None of these reaches the same evidence base in the same time: the index made a systematic search of 7,860 client-domain mails plus 1,804 transcripts possible in hours.

## Evidence

| Source type | Distinct ids | Citations | Share of citations | Bytes read | Of the index |
| --- | --- | --- | --- | --- | --- |
| Meeting transcripts (`items.kind = transcript`) | 16 | 95 | 52 % | 0.84 MB | 16 of 1,804 transcripts |
| Mail (`messages`) | 35 | 63 | 34 % | 29.56 MB | 35 of 785,760 (7,860 from the six clients' domains) |
| Documents (Gov Infonova.xlsx, a pptx) | 2 | 25 | 14 % | 4.85 MB | 2 of ~2.6 M items |
| **Total** | **53** | **183** | **100 %** | **35.25 MB** | of 207.8 GB stored (297,183 blobs) |

| Index table (read-only) | Rows (max rowid) |
| --- | --- |
| items | 2,599,060 |
| messages (mail) | 785,760 |
| wa_messages | 258,348 |
| content (full-text) | 514,678 |
| blobs (stored files) | 297,712 (207.8 GB unique) |
| transcript items | 1,804 |
| embed | 0 (no embeddings: all search was full-text + SQL) |

| Answer outcome (72 questions) | Count |
| --- | --- |
| client voice | 61 |
| Infonova view only | 3 |
| no evidence | 8 |
| labelled verbatim quotes | 123 |

## Q2: other paths, quality and cost

| Path | Quality against what was done | Cost (estimate) |
| --- | --- | --- |
| Real client interviews | Higher: real, current client voice; can ask follow-ups; no transcription errors | Weeks: scheduling 6 clients, ~1 h each plus prep and notes; uses client goodwill |
| M365 / Outlook search by client domain | The mail third only (63 of 183 citations); no meeting voice; no speaker labels from transcripts | Hours to days of manual reading per client; access to ex-staff mailboxes not assured |
| Microsoft Copilot over M365 | Fast summaries of mail and documents it can reach; no transcripts unless meetings were Teams-recorded with transcripts on; weaker source control (verbatim quotes and ids harder to prove) | Licence cost; quality not verified here |
| Asking the account managers | Infonova's memory of the client, i.e. "Infonova view", not client voice | Low cost; biased to recent and positive events |
| Re-listen to the recordings by hand | Can recover the meeting voice | ~1–2 h per recording × 16+ recordings, before any search across the other 1,788 |

## Method

The cited ids were classified by type with one read-only lookup each (`items.kind`, `messages`), and their stored sizes summed (`items.size`, `messages.size`). Index totals use `max(rowid)` (fast; approximate when rows were deleted) and `count(*)` for transcripts and client-domain mail. Answer and quote counts come from the README's table and from counting labelled quote lines in the notes. All connections used `mode=ro` and `query_only`, one short query each.

## Caveats

- "Quality would drop without the index" is a judgement from the source mix (52 % of citations are transcripts), not a measured comparison: nobody wrote the interviews without the index.
- The costs in Q2 are estimates, not timed.
- Mail bytes include attachments, so "bytes read" overstates the text actually read.
- The interviews are SIMULATED (built from GTM data, not client conversations). This analysis measures what they used, not whether their conclusions are right.
- 183 / 53 replace the earlier 257 count, which double-counted the v2 layout's repeated ids.

## Sources

- `C:\KAS-Corpus\Infonova\_index\KAS-7-input\` (handed over by GTM's side, 2026-12-01 10:41)
- `C:\KAS-Corpus\Infonova\_index\infonova-index.db` (read-only, CLAUDE.md v06)

## Document versions

| Version | Date (local) | By | What changed |
| --- | --- | --- | --- |
| v01 | 2026-12-01 10:55 | Claude (KAS-supervisor-Sofia) | Created: KAS-7-index-value-analysis, Q1–Q3 with numbers |
