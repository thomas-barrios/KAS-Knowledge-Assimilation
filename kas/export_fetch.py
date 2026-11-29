"""Step 4: Tier 1 to-do lists from the DB, plus the token and tick helpers the -IdList downloaders call.

  export_fetch.py lists [--out DIR] [--corpus DIR] [--tier 1|any] [--limit N]
      note5.csv   Tier 1 with a Note5 copy (one per canonical row, duplicates skipped) -> push_tier1.py
      sp.csv      Tier 1 SharePoint/OneDrive rows with no Note5 copy -> Sharepoint-Download-Libraries.ps1 -IdList
      gdrive.csv  Tier 1 Google Drive rows with no Note5 copy -> rclone
      mail.csv    Tier 1 messages not on disk -> Mail-Download.ps1 -IdList
  export_fetch.py token            app-only Graph token (certificate) on stdout
  export_fetch.py tick RESULTS.csv mark rows whose file arrived whole as fetched
"""
import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import db

CORPUS = r"D:\Projects\Data\GTM-Strategy-Execution\gtm-corpus"
FIELDS = ["kind", "id", "source", "drive_or_mailbox", "remote_id", "src_path", "size", "hash", "dest"]
BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def seg(s, cap=120):
    s = BAD.sub("_", str(s or "")).strip(" .")
    if s in ("", ".", ".."):
        s = "_"
    return s[:cap].strip(" .") or "_"


def rel_parts(path):
    return [seg(p) for p in re.split(r"[\\/]+", path or "") if p not in ("", ".", "..")]


def area_of(r):
    key = r["source_key"]
    if key.startswith("sp:"):
        site, lib = key[3:].split("|", 1)
        return os.path.join(seg(site.rstrip("/").rsplit("/", 1)[-1]), seg(lib))
    if key.startswith(("od:", "gd:")):
        return key[3:].split("@", 1)[0]
    return key.split(":", 1)[-1]


def item_dest(corpus, r):
    area = seg(r["client"]) if r["client"] else area_of(r)
    return os.path.normpath(os.path.join(corpus, seg(r["dept"] or "_unsorted"), area, *rel_parts(r["path"])))


def msg_dest(corpus, m):
    user = seg((m["mailbox"] or "_").split("@", 1)[0])
    try:
        stamp = datetime.fromisoformat((m["date"] or "").replace("Z", "+00:00")).strftime("%Y%m%d-%H%M%S")
    except ValueError:
        stamp = "nodate"
    return os.path.normpath(os.path.join(corpus, "_mail", user, *rel_parts(m["folder"]), f"{stamp}_{m['id']}.eml"))


NOTE5 = "n.local_path IS NOT NULL AND n.status='local'"


def lists(a):
    con = db.connect()
    tier = "" if a.tier == "any" else f"AND t.tier={int(a.tier)}"
    out = {k: [] for k in ("note5", "sp", "gdrive", "mail")}
    unresolved = 0
    note5 = {}
    for canon, path in con.execute(f"SELECT COALESCE(n.dup_of, n.id), n.local_path FROM items n WHERE {NOTE5} "
                                   "ORDER BY n.dup_of IS NOT NULL, n.id"):
        note5.setdefault(canon, path)
    # one row per dest: two different files (other library, other size) can map to the same corpus path, also
    # against files fetched earlier -> the later one gets ` ~<id>` before its extension
    taken = {p.lower() for (p,) in con.execute("SELECT local_path FROM items WHERE status='fetched' AND local_path IS NOT NULL")}

    def unique(dest, rid):
        if dest.lower() in taken:
            stem, ext = os.path.splitext(dest)
            dest = f"{stem} ~{rid}{ext}"
        taken.add(dest.lower())
        return dest

    rows = con.execute(f"""
        SELECT t.*, s.remote_id AS drive_id
        FROM items t LEFT JOIN sources s ON s.id=t.source_id
        WHERE t.dup_of IS NULL AND t.status NOT IN ('deleted','fetched','unfetchable') {tier}
        ORDER BY t.id""")
    for r in rows:
        dest = unique(item_dest(a.corpus, r), r["id"])
        base = {"kind": "item", "id": r["id"], "source": r["source_key"], "size": r["size"] or 0,
                "hash": r["hash"] or "", "dest": dest, "drive_or_mailbox": "", "remote_id": "", "src_path": ""}
        if r["id"] in note5:
            out["note5"].append({**base, "src_path": note5[r["id"]]})
        elif r["source_key"].startswith(("sp:", "od:")) and r["remote_id"] and r["drive_id"]:
            out["sp"].append({**base, "drive_or_mailbox": r["drive_id"], "remote_id": r["remote_id"]})
        elif r["source_key"].startswith("gd:") and r["remote_id"]:
            out["gdrive"].append({**base, "drive_or_mailbox": r["source_key"][3:], "remote_id": r["remote_id"]})
        else:
            unresolved += 1
    mtier = "" if a.tier == "any" else f"AND tier={int(a.tier)}"
    for m in con.execute(f"SELECT * FROM messages WHERE dup_of IS NULL AND status NOT IN ('deleted','fetched','unfetchable') {mtier} ORDER BY id"):
        base = {"kind": "msg", "id": m["id"], "source": f"mail:{m['mailbox']}", "drive_or_mailbox": m["mailbox"],
                "size": m["size"] or 0, "hash": m["message_id"] or "", "dest": msg_dest(a.corpus, m),
                "remote_id": "", "src_path": ""}
        if m["eml_path"]:
            out["note5"].append({**base, "src_path": m["eml_path"]})
        elif m["remote_id"]:
            out["mail"].append({**base, "remote_id": m["remote_id"]})
        else:
            unresolved += 1
    Path(a.out).mkdir(parents=True, exist_ok=True)
    total = 0
    for name, rs in out.items():
        rs = rs[:a.limit] if a.limit else rs
        with open(Path(a.out) / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, FIELDS)
            w.writeheader()
            w.writerows(rs)
        gb = sum(int(r["size"]) for r in rs) / 1e9
        total += gb
        print(f"{name:7} {len(rs):8} rows {gb:9.2f} GB  -> {Path(a.out) / (name + '.csv')}")
    print(f"total   {total:.2f} GB; unresolved (no Note5 copy and no remote id) {unresolved}")


def tick(a):
    con = db.connect()
    ok = bad = 0
    with open(a.results, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("ok", "").lower() not in ("1", "true", "ok"):
                continue
            dest, rid = r["dest"], int(r["id"])
            if r["kind"] == "msg":
                good = os.path.isfile(dest) and os.path.getsize(dest) > 0
                if good:
                    con.execute("UPDATE messages SET eml_path=?, status='fetched' WHERE id=?", (dest, rid))
            else:
                want = con.execute("SELECT size FROM items WHERE id=?", (rid,)).fetchone()
                good = bool(want) and os.path.isfile(dest) and os.path.getsize(dest) == (want["size"] or 0)
                if good:
                    con.execute("UPDATE items SET local_copy='corpus', local_path=?, status='fetched' WHERE id=?", (dest, rid))
            ok += good
            bad += not good
            if not good:
                print("size mismatch or missing:", r["kind"], rid, dest, file=sys.stderr)
    con.commit()
    print(f"ticked {ok}, rejected {bad}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lists")
    p.add_argument("--out", default=os.path.join(CORPUS, "_lists"))
    p.add_argument("--corpus", default=CORPUS)
    p.add_argument("--tier", default="1")
    p.add_argument("--limit", type=int, default=0)
    sub.add_parser("token")
    t = sub.add_parser("tick")
    t.add_argument("results")
    a = ap.parse_args()
    if a.cmd == "lists":
        lists(a)
    elif a.cmd == "tick":
        tick(a)
    else:
        from auth import m365_token
        print(m365_token())


if __name__ == "__main__":
    main()
