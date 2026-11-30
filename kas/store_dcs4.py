"""Move KAS videos to DCS4: hash both sides, verify, merge DCS4 media rows, cut over.

  store_dcs4.py hash DIR OUT.csv [--known MANIFEST]   name,size,sha256 for every *.mp4 in DIR (runs on either host);
                                                      with --known, reuse manifest sha256 where size matches
  store_dcs4.py verify NOTE5.csv DCS4.csv OUT.csv     join on name -> name,size_note5,size_dcs4,sha_note5,sha_dcs4,match
  store_dcs4.py merge SRC_MANIFEST DST_MANIFEST       append SRC ok/dup rows whose lesson id is not in DST, paths
                                                      rewritten to the Note5 corpus (run only after Mila stops)
  store_dcs4.py delete VERIFY.csv DIR LOG             delete DIR/<name> for match=True rows only, one log line each

Video names are <lesson id>.mp4; lesson.json `file` = media\\videos\\<id>.mp4.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

NOTE5_CORPUS = r"C:\KAS-Corpus\learning"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(8 << 20):
            h.update(b)
    return h.hexdigest()


def known_shas(manifest):
    """lesson id -> (size, sha256) from ok/dup manifest rows."""
    out = {}
    if manifest and Path(manifest).exists():
        for line in Path(manifest).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("lesson") and r.get("status") in ("ok", "dup") and r.get("sha256"):
                out[str(r["lesson"]["id"])] = (r["size"], r["sha256"])
    return out


def read_csv(p):
    with open(p, newline="", encoding="utf-8") as f:
        return {r["name"]: r for r in csv.DictReader(f)}


def cmd_hash(a):
    known = known_shas(a.known)
    out = Path(a.out)
    done = read_csv(out) if out.exists() else {}  # resumable
    new = not out.exists()
    with open(out, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["name", "size", "sha256", "src"])
        for p in sorted(Path(a.dir).glob("*.mp4")):
            if p.name in done:
                continue
            size = p.stat().st_size
            k = known.get(p.stem)
            if k and k[0] == size:
                sha, src = k[1], "manifest"
            else:
                t0 = time.time()
                sha, src = sha256(p), "hashed"
                print(f"{p.name} {size / 1e9:.2f} GB {time.time() - t0:.0f}s", flush=True)
            w.writerow([p.name, size, sha, src])
            f.flush()


def verify(n5, d4):
    rows = []
    for name in sorted(set(n5) | set(d4)):
        a, b = n5.get(name, {}), d4.get(name, {})
        ok = bool(a) and bool(b) and a["size"] == b["size"] and a["sha256"] == b["sha256"]
        rows.append({"name": name, "size_note5": a.get("size", ""), "size_dcs4": b.get("size", ""),
                     "sha_note5": a.get("sha256", ""), "sha_dcs4": b.get("sha256", ""), "match": str(ok)})
    return rows


def cmd_verify(a):
    rows = verify(read_csv(a.note5), read_csv(a.dcs4))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    n = sum(r["match"] == "True" for r in rows)
    print(f"match=True {n} of {len(rows)}")
    for r in rows:
        if r["match"] != "True":
            print("MISMATCH", r["name"], r["size_note5"], r["size_dcs4"])
    return 0 if n == len(rows) else 1


def rewrite(row, corpus=NOTE5_CORPUS):
    """Point a DCS4 manifest row's lesson.json path at the Note5 corpus (member stays relative)."""
    r = json.loads(json.dumps(row))
    member = r["member"].replace("/", "\\")
    r["member"] = member
    r["lesson"]["json"] = str(Path(corpus) / member)
    return r


def merge(src_lines, dst_ids):
    out = []
    for line in src_lines:
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not r.get("lesson") or r.get("status") not in ("ok", "dup"):
            continue
        lid = r["lesson"]["id"]
        if lid in dst_ids:
            continue
        dst_ids.add(lid)
        out.append(rewrite(r))
    return out


def cmd_merge(a):
    dst = Path(a.dst)
    ids = {json.loads(l)["lesson"]["id"] for l in dst.read_text(encoding="utf-8").splitlines()
           if l.strip() and '"lesson"' in l and json.loads(l).get("status") in ("ok", "dup")}
    rows = merge(Path(a.src).read_text(encoding="utf-8").splitlines(), ids)
    with open(dst, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"appended {len(rows)} rows to {dst}")


def cmd_delete(a):
    rows = read_csv(a.verify)
    d = Path(a.dir)
    n = 0
    with open(a.log, "a", encoding="utf-8") as log:
        for p in sorted(d.glob("*.mp4")):
            r = rows.get(p.name)
            if not r or r["match"] != "True" or str(p.stat().st_size) != r["size_note5"]:
                print("KEPT (not verified)", p.name)
                continue
            p.unlink()
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{p.name}\t{r['size_note5']}\t{r['sha_note5']}\n")
            log.flush()
            n += 1
    print(f"deleted {n}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("hash"); s.add_argument("dir"); s.add_argument("out"); s.add_argument("--known")
    s.set_defaults(f=cmd_hash)
    s = sp.add_parser("verify"); s.add_argument("note5"); s.add_argument("dcs4"); s.add_argument("out")
    s.set_defaults(f=cmd_verify)
    s = sp.add_parser("merge"); s.add_argument("src"); s.add_argument("dst"); s.set_defaults(f=cmd_merge)
    s = sp.add_parser("delete"); s.add_argument("verify"); s.add_argument("dir"); s.add_argument("log")
    s.set_defaults(f=cmd_delete)
    a = ap.parse_args()
    sys.exit(a.f(a) or 0)


if __name__ == "__main__":
    main()
