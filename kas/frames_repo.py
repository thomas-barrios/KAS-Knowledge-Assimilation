"""Land keyframes in C:\\InfonovaRepo (user decision 2026-11-28: all index + corpus on C:).

Each finished frames/<sha16>/ (index.json is written last) becomes v2 items of kind transcript-frames (skipped by
describe) under the video's source_key (youtube:infonova, or the recording's own). They are copied through repo.py's
Store (SHA blob, no overwrite). Only after every file of a folder verifies in the repo (size + SHA-256) is the D:
staging folder removed, and the items' local_path moved to the repo copy. CPU only.
"""
import hashlib, json, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assimilate  # noqa: E402
import repo  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MEDIA as OUT  # noqa: E402
KIND = "transcript-frames"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def owners():
    own = {}
    for line in (OUT / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if not r.get("sha256"):
            continue
        stem = r["sha256"][:16]
        key = r.get("source_key") or "youtube:infonova"
        if stem not in own or key == "youtube:infonova":
            own[stem] = (key, r.get("company") or "infonova")
    return own


def main():
    if (OUT / "PAUSE_DB").exists():  # index DB being moved: no DB writes
        print("frames: paused (PAUSE_DB present)")
        return
    lock = OUT / "frames_repo.lock"
    try:  # one instance at a time (register_loop + manual runs raced on 2026-11-28 00:23)
        fd = open(lock, "x")
    except FileExistsError:
        import time
        if time.time() - lock.stat().st_mtime < 3 * 3600:
            print("frames: another run holds the lock, skipped")
            return
        lock.unlink()
        fd = open(lock, "x")
    try:
        _main()
    finally:
        fd.close()
        lock.unlink(missing_ok=True)


def _main():
    own = owners()
    con = assimilate.connect()
    dirs = [d for d in sorted((OUT / "frames").iterdir()) if (d / "index.json").exists() and d.name in own]
    reg = 0
    with assimilate.run(con, "youtube-frames-register", "infonova", notes=f"{len(dirs)} folders") as run:
        for d in dirs:
            key, company = own[d.name]
            files = [{"path": f"frames/{d.name}/{p.name}", "local_path": str(p), "name": p.name,
                      "size": p.stat().st_size, "extra": {"kind": KIND, "video_sha16": d.name}}
                     for p in sorted(d.iterdir()) if p.is_file()]
            have = {r[0] for r in con.execute("SELECT path FROM items WHERE source_key=? AND path LIKE ?",
                                              (key, f"frames/{d.name}/%"))}
            new = [f for f in files if f["path"] not in have]
            if new:
                assimilate.register_files(con, key, new, company=company)
                con.execute("UPDATE items SET kind=?, noise_reason='' WHERE source_key=? AND path LIKE ? "
                            "AND kind IS NULL", (KIND, key, f"frames/{d.name}/%"))
                con.commit()
                reg += len(new)
                run.done += len(new)
                run.beat()
    # copy through repo.py's own store
    rc = repo.connect()
    rows = [(r, s, z) for route, r, s, z in repo.route_items(rc, f"AND kind='{KIND}'") if route == "corpus"]
    copied = "0 new"
    if rows:
        repo.guard()
        st = repo.Store(rc, repo.run_start(rc, "R-copy-frames", f"{len(rows)} rows"))
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda t: repo.copy_one(st, *t), rows))
        st.end("frames")
        copied = f"{st.done} copied, {st.failed} failed, {st.dups} dedup, {st.bytes / 1e9:.2f} GB"
    # verify each folder, then drop the D: staging copy
    removed = kept = freed = 0
    for d in dirs:
        if not d.exists():
            continue
        key, _ = own[d.name]
        items = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
            "SELECT path, repo_path, sha256, size FROM items WHERE source_key=? AND path LIKE ?",
            (key, f"frames/{d.name}/%"))}
        ok = True
        for p in (list(d.iterdir()) if d.exists() else []):
            it = items.get(f"frames/{d.name}/{p.name}")
            if not it or not it[0] or not Path(it[0]).exists():
                ok = False
                break
            rp = Path(it[0])
            if rp.stat().st_size != p.stat().st_size or sha(rp) != sha(p) or (it[1] and it[1] != sha(p)):
                ok = False
                break
        if not ok:
            kept += 1
            continue
        size = sum(p.stat().st_size for p in d.iterdir())
        con.execute("UPDATE items SET local_path=repo_path WHERE source_key=? AND path LIKE ? AND repo_path IS NOT NULL",
                    (key, f"frames/{d.name}/%"))
        con.commit()
        shutil.rmtree(d)
        removed += 1
        freed += size
    print(f"frames: {len(dirs)} folders, {reg} new items; repo copy {copied}; "
          f"verified+removed {removed} D: folders ({freed / 1e9:.2f} GB), kept {kept}")


if __name__ == "__main__":
    main()
