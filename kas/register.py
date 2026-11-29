"""Register finished YouTube transcripts as items (ARCHITECTURE.md § Source assimilation standard, stage 4).

One item per unique video (sha256): source_key youtube:infonova, path transcripts/<sha16>.txt, local_path the
speaker-labelled .txt that describe reads. extra carries the video name(s), duration, speakers, the .json/.diar.json,
audio and frames paths. Idempotent (ON CONFLICT on source_key+path); batches of 200 per transaction.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assimilate  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MEDIA as OUT  # noqa: E402
SOURCE_KEY = "curseduca:learning"  # KAS (was youtube:infonova)
COMPANY = "learning"
BATCH = 200


def stamp(s):
    """mm:ss (minutes keep counting past 60) so facts can cite t=mm:ss."""
    s = int(s or 0)
    return f"{s // 60:02d}:{s % 60:02d}"


def render(doc):
    utts = doc.get("utterances") or [{"start": s["start"], "speaker": s.get("speaker"), "text": s["text"]}
                                      for s in doc.get("segments", [])]
    return "\n".join(f"[{stamp(u['start'])} {u.get('speaker') or '?'}] {u['text']}" for u in utts)


def ref_query(iid):
    """FTS5 query for exactly ref 'item:<iid>' (tokenised as the phrase 'item <iid>' in column ref)."""
    return f'ref : "item {int(iid)}"'


def has_content(con, iid):
    return con.execute("SELECT 1 FROM content WHERE content MATCH ? LIMIT 1", (ref_query(iid),)).fetchone() is not None


PAUSE = OUT / "PAUSE_DB"  # present while the index DB is being moved: no DB writes, exit at once


def main():
    if PAUSE.exists():
        print("register: paused (PAUSE_DB present)")
        return
    rows = {}
    for line in (OUT / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("audio"):
            rows.setdefault(Path(r["audio"]).stem, []).append(r)
    files = []
    # KAS: every transcript, diarized or not (GTM registered only *.diar.json)
    for tj in sorted(p for p in (OUT / "transcripts").glob("*.json") if not p.name.endswith(".diar.json")):
        stem = tj.stem
        diar, tt = tj.with_name(stem + ".diar.json"), tj.with_name(stem + ".txt")
        doc = json.loads(tj.read_text(encoding="utf-8"))
        text = render(doc)
        if not tt.exists() or tt.read_text(encoding="utf-8") != text:
            tt.write_text(text, encoding="utf-8")
        mrows = rows.get(stem, [])
        yt = [m for m in mrows if not m.get("item_id")]
        rec = [m for m in mrows if m.get("item_id")]
        first = (yt or rec or [{}])[0]
        # one transcript per blob: filed under YouTube if the video is there, else under the recording's source
        skey = SOURCE_KEY if yt or not rec else rec[0]["source_key"]
        recordings = ([f"curseduca:{stem}"] if yt else []) + [f"item:{m['item_id']}" for m in rec]
        fidx = OUT / "frames" / stem / "index.json"
        files.append({
            "source_key": skey, "company": first.get("company") or COMPANY,
            "path": f"transcripts/{stem}.txt",
            "local_path": str(tt),
            "name": Path(doc.get("name") or stem).stem + ".txt",
            "size": tt.stat().st_size,
            "modified": first.get("zip_date"),
            "remote_id": doc.get("sha256"),
            "text": text, "lang": doc.get("language") if doc.get("language_probability") else "pt",
            "extra": {
                "kind": "transcript", "recording": recordings[0] if recordings else f"curseduca:{stem}",
                "recordings": recordings, "video_sha256": doc.get("sha256"),
                "video_names": sorted({m["name"] for m in mrows}), "takeout_members": sorted({m["member"] for m in mrows}),
                "video_size": first.get("size"), "duration_s": round(doc.get("duration_s") or 0, 1),
                "speakers": len(doc.get("speakers") or []), "model": doc.get("model"),
                "diarization": (doc.get("diarization") or {}).get("model"), "repeat_segments": doc.get("repeat_segments"),
                "json": str(tj), "diar_json": str(diar) if diar.exists() else None,
                "lesson": first.get("lesson"), "audio": str(OUT / "audio" / (stem + ".opus")),
                "frames_index": str(fidx) if fidx.exists() else None,
            },
        })
    con = assimilate.connect()
    # done = item row has kind=transcript and its text is in content
    # done = same text size already registered with content; a re-transcribed file (new size) is pushed again
    # content is FTS5: `ref = ?` scans every row (550k), so look refs up through the index with MATCH
    regd = {(r[0], r[1], r[2]): r[3] for r in con.execute(
        "SELECT source_key, path, size, id FROM items WHERE kind='transcript' AND path LIKE 'transcripts/%'")}
    done = {k for k, iid in regd.items() if has_content(con, iid)}
    new = [f for f in files if (f["source_key"], f["path"], f["size"]) not in done]
    with assimilate.run(con, "curseduca-register", COMPANY, notes=f"{len(new)} new of {len(files)}") as run:
        for i in range(0, len(new), BATCH):
            batch = new[i:i + BATCH]
            for f in batch:
                run.done += assimilate.register_files(con, f["source_key"], [f], company=f["company"])
                iid = con.execute("SELECT id FROM items WHERE source_key=? AND path=?",
                                  (f["source_key"], f["path"])).fetchone()[0]
                # v2 member (noise_reason ''); a changed text (redo) is copied to the repo again
                con.execute("UPDATE items SET kind='transcript', noise_reason='', repo_path=NULL, in_repo=0 "
                            "WHERE id=?", (iid,))
                con.execute("DELETE FROM content WHERE rowid IN (SELECT rowid FROM content WHERE content MATCH ?)",
                            (ref_query(iid),))
                con.execute("INSERT INTO content (ref, text, lang, ocr) VALUES (?,?,?,0)",
                            (f"item:{iid}", f["text"], f["lang"]))
                companions(con, f, iid)
            con.commit()
            run.beat()
    # older rows registered before the v2 flag
    con.execute("UPDATE items SET noise_reason='' WHERE kind IN ('transcript','transcript-json','transcript-diar',"
                "'transcript-audio') AND (path LIKE 'transcripts/%' OR path LIKE 'audio/%') AND noise_reason IS NULL")
    con.commit()
    for f in files:
        if (f["source_key"], f["path"], f["size"]) in done:
            iid = con.execute("SELECT id FROM items WHERE source_key=? AND path=?",
                              (f["source_key"], f["path"])).fetchone()[0]
            companions(con, f, iid)
    con.commit()
    copied = copy_to_repo()
    hours = sum(f["extra"]["duration_s"] for f in files) / 3600
    nyt = sum(1 for f in files if f["source_key"] == SOURCE_KEY)
    assimilate.system(con, "curseduca", COMPANY, items=nyt, cursor=f"{len(files)} transcripts",
                      last_run_at=assimilate.db.now(),
                      notes=f"course videos -> audio/transcripts/keyframes; transcripts registered as items ({hours:.1f} h)")
    print(f"registered {len(new)} new, {len(files)} total transcripts ({hours:.1f} h); repo copy {copied}")


COMPANION_KINDS = ("transcript-json", "transcript-diar", "transcript-audio")  # data files, not for describe


def companions(con, f, iid):
    """The .json, .diar.json and .opus of a transcript as v2 items next to it (same source_key), for the repo."""
    ex = f["extra"]
    rows = [(f"transcripts/{Path(ex['json']).name}", ex["json"], "transcript-json"),
            (f"transcripts/{Path(ex['diar_json']).name}", ex["diar_json"], "transcript-diar") if ex["diar_json"] else None,
            (f"audio/{Path(ex['audio']).name}", ex["audio"], "transcript-audio")]
    for path, local, kind in filter(None, rows):
        p = Path(local)
        if not p.exists():
            continue
        old = con.execute("SELECT id, size FROM items WHERE source_key=? AND path=?", (f["source_key"], path)).fetchone()
        if old and old[1] == p.stat().st_size:
            continue
        assimilate.register_files(con, f["source_key"], [{
            "path": path, "local_path": local, "name": p.name, "size": p.stat().st_size, "modified": f.get("modified"),
            "remote_id": f.get("remote_id"), "extra": {"kind": kind, "transcript_item": iid}}], company=f["company"])
        con.execute("UPDATE items SET kind=?, noise_reason='', repo_path=NULL, in_repo=0 WHERE source_key=? AND path=?",
                    (kind, f["source_key"], path))


def copy_to_repo():
    """repo.py's own copy path (SHA blob store, no overwrite) for these rows only; sets sha256/repo_path/in_repo."""
    import repo
    from concurrent.futures import ThreadPoolExecutor
    con = repo.connect()
    where = ("AND kind IN ('transcript','transcript-json','transcript-diar','transcript-audio') "
             "AND (path LIKE 'transcripts/%' OR path LIKE 'audio/%')")
    rows = [(r, s, z) for route, r, s, z in repo.route_items(con, where) if route == "corpus"]
    if not rows:
        return "0 new"
    repo.guard()
    st = repo.Store(con, repo.run_start(con, "R-copy-transcripts", f"{len(rows)} rows"))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda t: repo.copy_one(st, *t), rows))
    st.end("transcripts")
    return f"{st.done} copied, {st.failed} failed, {st.dups} dedup"


if __name__ == "__main__":
    main()
