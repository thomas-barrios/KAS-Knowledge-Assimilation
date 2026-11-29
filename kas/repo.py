"""Infonova repository v2 (plan .planning/todos/2026-11-27-infonova-repo-v2-plan.md): one SHA-256-deduped copy of every
v2 file and mail attachment on DCS4 C:\\InfonovaRepo; the index DB stays the inventory. Sources are only read.

  repo.py backup                 P0  sqlite backup API -> infonova-index-pre-repo.db (kept if present)
  repo.py migrate                P0  columns + blobs/attachments tables, repo folders
  repo.py nas-walk               P1  stat-only listing of the in-scope NAS shares into items (nas:<share>)
  repo.py mail-delta [--since D] [--mailbox M]  P2  Graph headers of mail received since D (default 2026-11-25), config mailboxes or M
  repo.py mark                   P3  noise_reason per unique row ('' = v2); rerun = recompute rows not yet in the repo
  repo.py report                 P3/P9 data/inventory/repo-v2-report.md
  repo.py copy corpus|nas        P4/P7 copy + hash from D: corpus / NAS
  repo.py note5                  P5  stream Note5 rows with push_tier1 (batches), then adopt what arrived
  repo.py cloud                  P6  SharePoint/OneDrive (Graph), Drive (rclone), Exchange-only mail (.eml to staging)
  repo.py mail                   P8  bodies -> content (FTS), attachments -> blobs; staging .eml removed after
  repo.py verify                 P9  checks + 200-blob rehash sample
Every command is resumable: rows with repo_path (items) or body_done (messages) are skipped; *.part files are redone.
"""
import argparse
import csv
import email
import hashlib
import html
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from email import policy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import db  # noqa: E402
from export_fetch import rel_parts, seg  # noqa: E402

from config import CORPUS_ROOT, REPO as _REPO  # noqa: E402
REPO = str(_REPO)
FILES = os.path.join(REPO, "files")
MAIL = os.path.join(REPO, "mail")
STAGE = os.path.join(REPO, "_staging", "mail")
BACKUP = str(CORPUS_ROOT / "kas-pre-repo.db")
REPORT = CORPUS_ROOT / "repo-report.md"
NAS = {  # source key -> root; thomasbarrios only Arquivo Morto (Terapia, Fotos e Vídeos never listed)
    "nas:infonova": r"\\wdmycloud\infonova",
    "nas:patricia-ops": r"\\wdmycloud\patriciapanuci\Infonova Ops",
    "nas:patricia-backup": r"\\wdmycloud\patriciapanuci\backup infonova",
    "nas:thomas-arquivo-morto": r"\\wdmycloud\thomasbarrios\Arquivo Morto",
}
DEPOIMENTOS = "2019-01-30 Depoimentos V"
GUARD = {str(CORPUS_ROOT.anchor): 50e9}
CHUNK = 1 << 20
NOISE_KIND = ("system", "site-code", "code", "media", "recording", "archive", "backup", "exhibit-asset",
              "credential")
NOISE_EXT = ("exe", "dll", "iso", "msi", "mp4", "mov", "mkv", "avi", "zip", "rar", "gz", "7z", "tar")
# every recording is transcribed (user, 2026-11-27), so audio/video stays in v2 whatever its kind
AV_EXT = ("mp4", "mov", "mkv", "avi", "wmv", "flv", "webm", "m4v", "3gp", "mpg", "mpeg", "ts",
          "mp3", "m4a", "wav", "ogg", "opus", "wma", "aac", "amr", "flac")
MIGRATE = [("items", "sha256", "TEXT"), ("items", "repo_path", "TEXT"), ("items", "in_repo", "INTEGER DEFAULT 0"),
           ("items", "noise_reason", "TEXT"), ("messages", "in_repo", "INTEGER DEFAULT 0"),
           ("messages", "noise_reason", "TEXT"), ("messages", "body_done", "INTEGER DEFAULT 0")]
TABLES = """
CREATE TABLE IF NOT EXISTS blobs (sha256 TEXT PRIMARY KEY, size INTEGER, repo_path TEXT, first_kind TEXT,
    first_id INTEGER, copied_at TEXT);
CREATE TABLE IF NOT EXISTS attachments (msg_id INTEGER, name TEXT, sha256 TEXT, size INTEGER,
    PRIMARY KEY (msg_id, name, sha256));
CREATE INDEX IF NOT EXISTS items_sha ON items(sha256);
CREATE INDEX IF NOT EXISTS items_noise ON items(noise_reason, in_repo);
CREATE INDEX IF NOT EXISTS messages_noise ON messages(noise_reason, in_repo);
"""


def long(p):
    p = os.path.abspath(p)
    return p if p.startswith("\\\\") else "\\\\?\\" + p


def connect():
    con = sqlite3.connect(db.CONFIG["db_path"], timeout=60, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    return con


def run_start(con, step, notes=""):
    rid = con.execute("INSERT INTO runs (step, machine, started_at, heartbeat_at, notes) VALUES (?,?,?,?,?)",
                      (step, socket.gethostname(), db.now(), db.now(), notes)).lastrowid
    con.commit()
    return rid


def run_beat(con, rid, done, failed, notes=None, end=False):
    con.execute("UPDATE runs SET heartbeat_at=?, done=?, failed=?, notes=COALESCE(?, notes), ended_at=? WHERE id=?",
                (db.now(), done, failed, notes, db.now() if end else None, rid))
    con.commit()


def guard():
    for drive, need in GUARD.items():
        free = shutil.disk_usage(drive).free
        if free < need:
            sys.exit(f"STOP: {drive} free {free / 1e9:.1f} GB < {need / 1e9:.0f} GB")


# ---------- P0


def cmd_backup(a):
    if os.path.exists(BACKUP):
        print(f"backup exists: {BACKUP}")
        return
    src = sqlite3.connect(db.CONFIG["db_path"], timeout=60)
    dst = sqlite3.connect(BACKUP + ".part")
    src.backup(dst)  # one step = one read snapshot (WAL): a live writer cannot force a restart
    dst.close()
    src.close()
    os.replace(BACKUP + ".part", BACKUP)
    print(f"backup {BACKUP} {os.path.getsize(BACKUP) / 1e9:.2f} GB")


def cmd_migrate(a):
    con = connect()
    for table, col, decl in MIGRATE:
        if col not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
            con.commit()
            print(f"added {table}.{col}")
    con.executescript(TABLES)
    con.commit()
    for d in (FILES, MAIL, STAGE):
        os.makedirs(d, exist_ok=True)
    print(f"schema ok; C: free {shutil.disk_usage('C:').free / 1e9:.1f} GB")


# ---------- P1


def cmd_nas_walk(a):
    from list_local import walk
    con = connect()
    for key, root in NAS.items():
        rid = run_start(con, "R-P1-nas-walk", root)
        batch, n, size = [], 0, 0
        for e, s, _ in walk(root):
            rel = os.path.relpath(e.path, root)
            if os.path.basename(rel).lower() in ("desktop.ini", "thumbs.db", ".ds_store"):
                continue
            batch.append((key, rel, e.name, os.path.splitext(e.name)[1].lstrip(".").lower(), s.st_size,
                          datetime.fromtimestamp(s.st_mtime).astimezone().isoformat(timespec="seconds"),
                          key[4:], e.path))
            size += s.st_size
            if len(batch) >= 5000:
                n += nas_flush(con, batch, rid, n)
        n += nas_flush(con, batch, rid, n)
        run_beat(con, rid, n, 0, f"{root}: {n} files {size / 1e9:.1f} GB", end=True)
        print(f"{key}: {n} files, {size / 1e9:.1f} GB", flush=True)


def nas_flush(con, batch, rid, n):
    con.executemany(
        "INSERT INTO items (source_key, path, name, ext, size, modified, local_copy, local_path, status) "
        "VALUES (?,?,?,?,?,?,?,?, 'local') ON CONFLICT (source_key, path) DO UPDATE SET size=excluded.size, "
        "modified=excluded.modified, local_path=excluded.local_path", batch)
    k = len(batch)
    batch.clear()
    run_beat(con, rid, n + k, 0)
    return k


# ---------- P2


def cmd_mail_delta(a):
    from auth import CONFIG, graph
    from list_mail import MSIZE, SEL, addrs, ext, folders
    con = connect()
    rid = run_start(con, "R-P2-mail-delta", f"since {a.since}")
    added = failed = 0
    for upn in [a.mailbox] if a.mailbox else CONFIG["mailboxes"]:
        have = {r[0] for r in con.execute("SELECT message_id FROM messages WHERE mailbox=? AND message_id IS NOT NULL",
                                          (upn,))}
        for fid, path, count, _ in folders(upn):
            if not count:
                continue
            url = (f"users/{upn}/mailFolders/{fid}/messages?$top=500&$select={SEL}&$expand={MSIZE}"
                   f"&$filter=receivedDateTime ge {a.since}T00:00:00Z")
            while url:
                r = graph(url)
                if r.status_code != 200:
                    failed += 1
                    print(f"FAIL {upn}{path}: {r.status_code} {r.text[:150]}", flush=True)
                    break
                j = r.json()
                rows = []
                for m in j["value"]:
                    mid = m.get("internetMessageId")
                    if mid in have:
                        continue
                    have.add(mid)
                    snd = ((m.get("from") or {}).get("emailAddress") or {}).get("address", "")
                    rows.append((mid, m["id"], upn, path, m.get("receivedDateTime"), snd,
                                 snd.rsplit("@", 1)[-1].lower() if "@" in snd else None, addrs(m.get("toRecipients")),
                                 addrs(m.get("ccRecipients")), m.get("subject"), int(bool(m.get("hasAttachments"))),
                                 ext(m), m.get("conversationId")))
                con.executemany("INSERT OR IGNORE INTO messages (message_id, remote_id, mailbox, folder, date, sender, "
                                "sender_domain, to_addrs, cc_addrs, subject, has_attachments, size, thread, status) "
                                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, 'missing')", rows)
                added += len(rows)
                run_beat(con, rid, added, failed)
                url = j.get("@odata.nextLink")
        print(f"{upn}: total new so far {added}", flush=True)
    run_beat(con, rid, added, failed, f"since {a.since}: {added} new, {failed} folder failures", end=True)
    print(f"new messages {added}, failed folders {failed}")


# ---------- P3


def cmd_mark(a):
    con = connect()
    rid = run_start(con, "R-P3-mark")
    kinds = ",".join(f"'{k}'" for k in NOISE_KIND)
    exts = ",".join(f"'{e}'" for e in NOISE_EXT)
    av = ",".join(f"'{e}'" for e in AV_EXT)
    n = con.execute(f"""UPDATE items SET noise_reason = CASE
        WHEN noise_reason = 'superseded' THEN 'superseded'
        WHEN status IN ('deleted','unfetchable') THEN status
        WHEN dup_of IS NOT NULL THEN 'dup'
        WHEN source_key LIKE 'filelist:%' THEN 'no-source'
        WHEN status = 'online-only' THEN 'online-only'
        WHEN source_key = 'nas:infonova' AND path LIKE '{DEPOIMENTOS}%' THEN ''
        WHEN lower(coalesce(ext,'')) = 'pst' THEN 'pst'
        WHEN name LIKE '~$%' THEN 'lock-file'
        WHEN path LIKE '%08_Arquivos_Equipamentos_Expositivos%' THEN 'exhibit'
        WHEN kind = 'credential' THEN 'credential'
        WHEN lower(coalesce(ext,'')) IN ({av}) THEN ''
        WHEN kind IN ({kinds}) THEN kind
        WHEN lower(coalesce(ext,'')) IN ({exts}) THEN 'ext:' || lower(ext)
        ELSE '' END
        WHERE coalesce(in_repo,0) = 0""").rowcount
    con.commit()
    m = con.execute("""UPDATE messages SET noise_reason = CASE
        WHEN status IN ('unfetchable','legacy-index') THEN status
        WHEN dup_of IS NOT NULL THEN 'dup'
        WHEN sender_class IN ('noreply','junk') THEN sender_class
        ELSE '' END
        WHERE coalesce(in_repo,0) = 0""").rowcount
    con.commit()
    run_beat(con, rid, n + m, 0, f"items {n}, messages {m}", end=True)
    print(f"marked items {n}, messages {m}")
    cmd_report(a)


def route_items(con, where=""):
    """v2 items not yet in the repo -> (route, row, src_path, src_size)."""
    n5 = {}
    for dup_of, path, size in con.execute(
            "SELECT dup_of, local_path, size FROM items WHERE dup_of IS NOT NULL AND status='local' "
            "AND local_path IS NOT NULL AND source_key LIKE 'Note5:%' ORDER BY id"):
        n5.setdefault(dup_of, (path, size))
    for r in con.execute(f"SELECT * FROM items WHERE noise_reason='' AND repo_path IS NULL {where}"):
        k = r["source_key"]
        if r["status"] == "fetched" and r["local_path"]:
            yield "corpus", r, r["local_path"], r["size"]
        elif k.startswith("nas:"):
            yield "nas", r, r["local_path"], r["size"]
        elif k.startswith("Note5:") and r["status"] == "local" and r["local_path"]:
            yield "note5", r, r["local_path"], r["size"]
        elif r["id"] in n5:
            yield "note5", r, *n5[r["id"]]
        elif k.startswith(("sp:", "od:", "gd:")):
            yield "cloud", r, None, r["size"]
        else:
            yield "none", r, None, r["size"]


def route_msgs(con):
    for m in con.execute("SELECT * FROM messages WHERE noise_reason='' AND coalesce(body_done,0)=0"):
        p = m["eml_path"] or ""
        if os.path.exists(stage_path(m)):
            yield "staged", m
        elif m["status"] == "fetched" and p.upper().startswith("D:"):
            yield "corpus", m
        elif p.upper().startswith("C:"):
            yield "note5", m
        elif m["remote_id"]:
            yield "exchange", m
        else:
            yield "none", m


def cmd_report(a):
    con = connect()
    out = [f"# Repository v2 report\n\nGenerated {datetime.now():%Y-%m-%d %H:%M} by `tools/index/repo.py report` from "
           f"`{db.CONFIG['db_path']}`. GB = 10^9 bytes. v2 = `noise_reason = ''`.\n"]
    rep = con.execute("SELECT count(*), round(coalesce(sum(size),0)/1e9,2) FROM blobs").fetchone()
    ali = con.execute("SELECT count(*) FROM items WHERE repo_path IS NOT NULL").fetchone()[0]
    att = con.execute("SELECT count(*) FROM attachments").fetchone()[0]
    done = con.execute("SELECT count(*) FROM messages WHERE body_done=1").fetchone()[0]
    out.append("## In the repository\n\n| | Count | GB |\n| --- | --- | --- |")
    out.append(f"| Blobs (real files on C:) | {rep[0]:,} | {rep[1]} |")
    out.append(f"| Items pointing to a blob | {ali:,} | |")
    out.append(f"| Attachments recorded | {att:,} | |")
    out.append(f"| Messages with body in the DB | {done:,} | |")
    out.append(f"\nC: free {shutil.disk_usage('C:').free / 1e9:.1f} GB.\n")
    agg = {}
    for route, r, _, size in route_items(con):
        c = agg.setdefault(route, [0, 0])
        c[0] += 1
        c[1] += size or 0
    out.append("## v2 files still to copy, by route\n\n| Route | Files | GB |\n| --- | --- | --- |")
    out += [f"| {k} | {v[0]:,} | {v[1] / 1e9:.1f} |" for k, v in sorted(agg.items())]
    magg = {}
    for route, m in route_msgs(con):
        c = magg.setdefault(route, [0, 0])
        c[0] += 1
        c[1] += m["size"] or 0
    out.append("\n## v2 messages still to process, by route\n\n| Route | Messages | GB |\n| --- | --- | --- |")
    out += [f"| {k} | {v[0]:,} | {v[1] / 1e9:.1f} |" for k, v in sorted(magg.items())]
    out.append("\n## v2 files by dept (all, copied or not)\n\n| Dept | Files | GB |\n| --- | --- | --- |")
    for d, n, gb in con.execute("SELECT coalesce(dept,'(none)'), count(*), round(sum(coalesce(size,0))/1e9,1) "
                                "FROM items WHERE noise_reason='' GROUP BY 1 ORDER BY 3 DESC"):
        out.append(f"| {d} | {n:,} | {gb} |")
    out.append("\n## Rows left out (index only), by reason\n\n| Table | Reason | Rows | GB |\n| --- | --- | --- | --- |")
    for t in ("items", "messages"):
        for reason, n, gb in con.execute(f"SELECT noise_reason, count(*), round(sum(coalesce(size,0))/1e9,1) FROM {t} "
                                         "WHERE noise_reason <> '' GROUP BY 1 ORDER BY 3 DESC"):
            out.append(f"| {t} | {reason} | {n:,} | {gb} |")
    nas = con.execute("SELECT source_key, count(*), round(sum(size)/1e9,1), sum(noise_reason=''), "
                      "round(sum(CASE WHEN noise_reason='' THEN size ELSE 0 END)/1e9,1) FROM items "
                      "WHERE source_key LIKE 'nas:%' GROUP BY 1").fetchall()
    if nas:
        out.append("\n## NAS shares\n\n| Share | Files | GB | v2 files | v2 GB |\n| --- | --- | --- | --- | --- |")
        out += [f"| {k} | {n:,} | {gb} | {vn:,} | {vg} |" for k, n, gb, vn, vg in nas]
    fail = con.execute("SELECT count(*) FROM items WHERE noise_reason='' AND extra LIKE '%repo_error%'").fetchone()[0]
    out.append(f"\nItems with a repo copy error recorded: {fail:,}.\n")
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


# ---------- copy core


def item_target(r):
    k = r["source_key"]
    if k.startswith("sp:"):
        site, lib = k[3:].split("|", 1)
        area = ["sp", seg(site.rstrip("/").rsplit("/", 1)[-1] or "root"), seg(lib)]
    elif k.startswith(("od:", "gd:")):
        area = [k[:2], seg(k[3:].split("@", 1)[0])]
    elif k.startswith("nas:"):
        area = ["nas", seg(k[4:])]
    else:
        area = [seg(k.split(":", 1)[0].lower()), seg(k.split(":", 1)[-1])]
    parts = rel_parts(r["path"]) or [seg(r["name"] or str(r["id"]))]
    return os.path.join(FILES, *area, *parts)


def hash_copy(src, dst_part):
    h, n = hashlib.sha256(), 0
    os.makedirs(long(os.path.dirname(dst_part)), exist_ok=True)
    with open(long(src), "rb") as f, open(long(dst_part), "wb") as o:
        while c := f.read(CHUNK):
            h.update(c)
            o.write(c)
            n += len(c)
    return h.hexdigest(), n


def hash_file(p):
    h, n = hashlib.sha256(), 0
    with open(long(p), "rb") as f:
        while c := f.read(CHUNK):
            h.update(c)
            n += len(c)
    return h.hexdigest(), n


class Store:
    """Single DB writer for worker threads: blob dedup decided under one lock."""

    def __init__(self, con, rid):
        self.con, self.rid, self.lock = con, rid, threading.Lock()
        self.done = self.failed = self.dups = 0
        self.bytes = 0

    def place(self, kind, oid, sha, size, part, final):
        """part (our own copy) -> final unless the bytes already are a blob; returns the blob path."""
        with self.lock:
            stem, ext = os.path.splitext(final)
            n = 0  # several same-name files (e.g. image.png x5 in one mail): each needs its own path
            while os.path.exists(long(final)) and hash_file(final)[0] != sha:
                n += 1
                final = f"{stem}~{oid}{ext}" if n == 1 else f"{stem}~{oid}-{n}{ext}"
            # claim the hash first, committed at once: parallel repo.py processes then never store it twice
            claimed = self.con.execute("INSERT OR IGNORE INTO blobs VALUES (?,?,?,?,?,?)",
                                       (sha, size, final, kind, oid, db.now())).rowcount
            self.con.commit()
            if not claimed:
                have = self.con.execute("SELECT repo_path FROM blobs WHERE sha256=?", (sha,)).fetchone()[0]
                if os.path.exists(long(have)) and os.path.normcase(have) != os.path.normcase(final):
                    os.remove(long(part))
                    self.dups += 1
                    return have
                self.con.execute("UPDATE blobs SET repo_path=?, copied_at=? WHERE sha256=?", (final, db.now(), sha))
                self.con.commit()  # claimed earlier but the file never landed (crash): this copy fills it
            os.replace(long(part), long(final))
            self.bytes += size
            return final

    def item_ok(self, iid, sha, path):
        with self.lock:
            self.con.execute("UPDATE items SET sha256=?, repo_path=?, in_repo=1 WHERE id=?", (sha, path, iid))
            self.con.commit()
            self.done += 1
            self._beat()

    def item_fail(self, iid, err):
        with self.lock:
            self.con.execute("UPDATE items SET extra=json_set(coalesce(extra,'{}'), '$.repo_error', ?) WHERE id=?",
                             (str(err)[:300], iid))
            self.con.commit()
            self.failed += 1
            self._beat()

    def _beat(self):
        if (self.done + self.failed) % 200 == 0:
            run_beat(self.con, self.rid, self.done, self.failed,
                     f"{self.bytes / 1e9:.2f} GB new, {self.dups} dedup hits")
            guard()
            print(f"{db.now()} done {self.done} failed {self.failed} dedup {self.dups} "
                  f"{self.bytes / 1e9:.2f} GB", flush=True)

    def end(self, label):
        run_beat(self.con, self.rid, self.done, self.failed,
                 f"{label}: {self.bytes / 1e9:.2f} GB new, {self.dups} dedup hits", end=True)
        print(f"{label}: done {self.done}, failed {self.failed}, dedup {self.dups}, {self.bytes / 1e9:.2f} GB new")


def copy_one(st, r, src, size):
    final = item_target(r)
    part = final + ".part"
    try:
        sha, n = hash_copy(src, part)
        path = st.place("item", r["id"], sha, n, part, final)
        st.item_ok(r["id"], sha, path)
    except Exception as e:
        try:
            if os.path.exists(long(part)):
                os.remove(long(part))
        except OSError:
            pass
        st.item_fail(r["id"], e)


def cleanup_parts(root):
    n = 0
    for dp, _, fs in os.walk(long(root)):
        for f in fs:
            fp = os.path.join(dp, f)
            try:  # only abandoned ones: a parallel repo.py may be writing a fresh .part right now
                if f.endswith(".part") and time.time() - os.path.getctime(fp) > 12 * 3600:  # Note5 batches land .part files over hours
                    os.remove(fp)
                    n += 1
            except OSError:
                pass
    if n:
        print(f"removed {n} stale .part files under {root}")


def cmd_copy(a):
    guard()
    cleanup_parts(FILES)
    con = connect()
    rows = [(r, s, z) for route, r, s, z in route_items(con) if route == a.route]
    rows = rows[:a.limit] if a.limit else rows
    print(f"{a.route}: {len(rows)} files, {sum(z or 0 for _, _, z in rows) / 1e9:.1f} GB, {a.threads} threads", flush=True)
    st = Store(con, run_start(con, f"R-copy-{a.route}", f"{len(rows)} rows"))
    with ThreadPoolExecutor(a.threads) as ex:
        for f in as_completed([ex.submit(copy_one, st, r, s, z) for r, s, z in rows]):
            f.result()
    st.end(a.route)


# ---------- P5 Note5


def stage_path(m):
    return os.path.join(STAGE, seg((m["mailbox"] or "_").split("@", 1)[0]), f"{m['id']}.eml")


def note5_rows(con):
    rows = []
    for route, r, src, size in route_items(con):
        if route == "note5":
            rows.append({"kind": "item", "id": r["id"], "src_path": src, "size": size or 0,
                         "dest": item_target(r)})
    for route, m in route_msgs(con):
        if route == "note5":
            rows.append({"kind": "msg", "id": m["id"], "src_path": m["eml_path"], "size": "", "dest": stage_path(m)})
    return rows


def cmd_note5(a):
    guard()
    con = connect()
    here = os.path.dirname(os.path.abspath(__file__))
    lists = os.path.join(REPO, "_lists")
    os.makedirs(lists, exist_ok=True)
    full = os.path.join(lists, "note5-all.csv")
    rows = note5_rows(con)
    rid = run_start(con, "R-P5-note5", f"{len(rows)} rows")
    total = adopt_existing(con, [r for r in rows if r["kind"] == "item"])
    for _ in range(a.rounds):
        # rebuilt every round: a deduped row leaves no file at its own dest, so a fixed list would resend it
        rows = note5_rows(con)
        if not rows:
            break
        with open(full, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, ["kind", "id", "src_path", "size", "dest"])
            w.writeheader()
            w.writerows(rows)
        print(f"note5 left: {sum(r['kind'] == 'item' for r in rows)} files, "
              f"{sum(r['kind'] == 'msg' for r in rows)} .eml", flush=True)
        before = set(Path(lists).glob("push-*"))
        p = subprocess.run([sys.executable, os.path.join(here, "push_tier1.py"), "pull", full, "--corpus", REPO,
                            "--no-tick", "--limit", str(a.batch), "--all", full], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        print(p.stdout.strip(), p.stderr.strip()[-500:], flush=True)
        new = sorted(set(Path(lists).glob("push-*")) - before)
        if not new:
            break  # nothing left to send
        res = new[-1] / "results.csv"
        got = 0
        if res.exists():
            with open(res, encoding="utf-8", newline="") as f:
                got = sum(r["ok"] == "1" for r in csv.DictReader(f))
            total += adopt(con, res)
        run_beat(con, rid, total, 0, f"adopted {total}")
        if not got:
            break  # a round where nothing arrived: the rest are failing rows, see results.csv
    run_beat(con, rid, total, 0, f"adopted {total}", end=True)


def adopt_existing(con, rows):
    """After a crash: files that already arrived (push skips them) but were never recorded get adopted now."""
    found = []
    for r in rows:
        d = r["dest"]
        if os.path.exists(long(d + ".adopt")) and not os.path.exists(long(d)):
            os.replace(long(d + ".adopt"), long(d))
        if os.path.isfile(long(d)) and os.path.getsize(long(d)) == int(r["size"] or -1):
            found.append({"kind": "item", "id": r["id"], "dest": d, "ok": "1", "error": ""})
    if not found:
        return 0
    tmp = os.path.join(REPO, "_lists", f"readopt-{datetime.now():%Y%m%d-%H%M%S}.csv")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["kind", "id", "dest", "ok", "error"])
        w.writeheader()
        w.writerows(found)
    return adopt(con, Path(tmp))


def adopt(con, res):
    """Files push_tier1 placed at their final repo path: hash, dedup against blobs, record."""
    st = Store(con, run_start(con, "R-P5-adopt", str(res)))
    with open(res, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["kind"] != "item":
                continue
            iid = int(r["id"])
            if r["ok"] != "1":
                st.item_fail(iid, r["error"] or "not arrived")
                continue
            try:
                final = r["dest"]
                part = final + ".adopt"
                os.replace(long(final), long(part))
                sha, n = hash_file(part)
                path = st.place("item", iid, sha, n, part, final)
                st.item_ok(iid, sha, path)
            except Exception as e:
                st.item_fail(iid, e)
    st.end(f"adopt {res.parent.name}")
    return st.done


# ---------- P6 cloud


def cmd_cloud(a):
    guard()
    cleanup_parts(FILES)
    con = connect()
    from auth import CONFIG, graph
    drives = {r[0]: r[1] for r in con.execute("SELECT id, remote_id FROM sources WHERE remote_id IS NOT NULL")}
    rows = [] if a.mail_only else [r for route, r, _, _ in route_items(con) if route == "cloud"]
    msgs = [] if a.files_only else [m for route, m in route_msgs(con) if route == "exchange"]
    if a.limit:
        rows, msgs = rows[:a.limit], msgs[:a.limit]
    print(f"cloud: {len(rows)} files {sum(r['size'] or 0 for r in rows) / 1e9:.1f} GB, {len(msgs)} messages", flush=True)
    st = Store(con, run_start(con, "R-P6-cloud", f"{len(rows)} files, {len(msgs)} msgs"))
    gd_env, tmp_root = {}, tempfile.mkdtemp(prefix="repo-gd-", dir=REPO)

    def one(r):
        final = item_target(r)
        part = final + ".part"
        try:
            k = r["source_key"]
            if k.startswith("gd:"):
                import fetch_gdrive
                acct = k[3:]
                if acct not in gd_env:
                    gd_env[acct] = fetch_gdrive.rclone_env(acct)
                os.makedirs(long(os.path.dirname(final)), exist_ok=True)
                got, err = fetch_gdrive.fetch({"dest": part, "size": r["size"] or 0, "hash": r["hash"] or "",
                                               "remote_id": r["remote_id"]}, gd_env[acct], tmp_root)
                if not got:
                    raise RuntimeError(err)
                if got != part:  # native export: suffix added
                    final = final + got[len(part):]
                    os.replace(long(got), long(final + ".part"))
                    part = final + ".part"
                sha, n = hash_file(part)
            else:
                drive = drives.get(r["source_id"])
                if not drive:
                    raise RuntimeError("no drive id for source")
                resp = graph(f"drives/{drive}/items/{r['remote_id']}/content", stream=True)
                if resp.status_code != 200:
                    raise RuntimeError(f"{resp.status_code} {resp.text[:150]}")
                os.makedirs(long(os.path.dirname(part)), exist_ok=True)
                h, n = hashlib.sha256(), 0
                with open(long(part), "wb") as o:
                    for c in resp.iter_content(CHUNK):
                        h.update(c)
                        o.write(c)
                        n += len(c)
                sha = h.hexdigest()
            path = st.place("item", r["id"], sha, n, part, final)
            st.item_ok(r["id"], sha, path)
        except Exception as e:
            if os.path.exists(long(part)):
                os.remove(long(part))
            st.item_fail(r["id"], e)

    def one_msg(m):
        dst = stage_path(m)
        try:
            resp = mime_once(m)
            if resp.status_code == 500 and "MimeContentConversionFailed" in resp.text:
                data = eml_from_json(graph, m)  # Exchange cannot render MIME for some items
            elif resp.status_code != 200:
                raise RuntimeError(f"{resp.status_code} {resp.text[:150]}")
            else:
                data = resp.content
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst + ".part", "wb") as o:
                o.write(data)
            os.replace(dst + ".part", dst)
            with st.lock:
                st.done += 1
                st._beat()
        except Exception as e:
            with st.lock:
                st.con.execute("UPDATE messages SET extra=json_set(coalesce(extra,'{}'), '$.repo_error', ?) WHERE id=?",
                               (str(e)[:300], m["id"]))
                st.con.commit()
                st.failed += 1
                st._beat()

    with ThreadPoolExecutor(a.threads) as ex:
        futs = [ex.submit(one, r) for r in rows] + [ex.submit(one_msg, m) for m in msgs]
        for f in as_completed(futs):
            f.result()
    shutil.rmtree(tmp_root, ignore_errors=True)
    st.end("cloud")


def mime_once(m):
    """/$value without auth.graph's 5xx backoff: a MIME conversion 500 is permanent, so skip ~4 min of retries."""
    import auth
    url = f"{auth.GRAPH}/users/{m['mailbox']}/messages/{m['remote_id']}/$value"
    for attempt in range(8):
        r = auth._session.get(url, headers={"Authorization": f"Bearer {auth.m365_token('https://graph.microsoft.com')}"}, timeout=120)
        if r.status_code == 500 and "MimeContentConversionFailed" in r.text:
            return r
        if r.status_code in (429, 503, 504) or r.status_code >= 500:
            time.sleep(int(r.headers.get("Retry-After", 2 ** attempt)))
            continue
        return r
    return r


def eml_from_json(graph, m):
    """Rebuild an .eml from Graph JSON (headers, body, file attachments) when /$value fails."""
    import base64
    from email.message import EmailMessage
    base = f"users/{m['mailbox']}/messages/{m['remote_id']}"
    r = graph(f"{base}?$select=subject,from,toRecipients,ccRecipients,receivedDateTime,internetMessageId,body")
    if r.status_code != 200:
        raise RuntimeError(f"json {r.status_code} {r.text[:150]}")
    j = r.json()
    e = EmailMessage()
    addr = lambda x: (x or {}).get("emailAddress", {}).get("address", "")
    e["Subject"] = j.get("subject") or ""
    e["From"] = addr(j.get("from"))
    e["To"] = ", ".join(addr(x) for x in j.get("toRecipients") or [])
    if j.get("ccRecipients"):
        e["Cc"] = ", ".join(addr(x) for x in j["ccRecipients"])
    e["Date"] = j.get("receivedDateTime") or ""
    e["Message-ID"] = j.get("internetMessageId") or ""
    e["X-Repo-Rebuilt"] = "graph-json"
    body = j.get("body") or {}
    e.set_content(body.get("content") or "", subtype="html" if body.get("contentType") == "html" else "plain")
    a = graph(f"{base}/attachments")
    for att in (a.json().get("value", []) if a.status_code == 200 else []):
        if att.get("contentBytes"):
            mt = (att.get("contentType") or "application/octet-stream").split("/", 1)
            e.add_attachment(base64.b64decode(att["contentBytes"]), maintype=mt[0],
                             subtype=mt[1] if len(mt) > 1 else "octet-stream", filename=att.get("name") or "att")
    return e.as_bytes()


# ---------- P8 mail


TAG = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)


def body_text(msg):
    part = msg.get_body(preferencelist=("plain", "html"))
    if not part:
        return ""
    try:
        t = part.get_content()
    except Exception:
        t = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if part.get_content_type() == "text/html":
        t = html.unescape(TAG.sub(" ", t))
    return re.sub(r"[ \t\r\f\v]+", " ", t).strip()


def mail_one(st, route, m, have_text):
    src = stage_path(m) if route == "staged" else m["eml_path"]
    try:
        with open(long(src), "rb") as f:
            msg = email.message_from_binary_file(f, policy=policy.default)
        text = None if f"msg:{m['id']}" in have_text else body_text(msg)
        base = os.path.join(MAIL, seg((m["mailbox"] or "_").split("@", 1)[0]), *rel_parts(m["folder"]), str(m["id"]))
        atts = []
        for i, p in enumerate(msg.iter_attachments()):
            data = p.get_payload(decode=True) or b""
            if p.get_content_maintype() == "image" and len(data) < 10240:
                continue  # signatures, logos
            name = seg(p.get_filename() or f"part{i}")
            sha = hashlib.sha256(data).hexdigest()
            final = os.path.join(base, name)
            part = final + ".part"
            os.makedirs(long(base), exist_ok=True)
            with open(long(part), "wb") as o:
                o.write(data)
            st.place("att", m["id"], sha, len(data), part, final)
            atts.append((m["id"], name, sha, len(data)))
        with st.lock:
            if text is not None:
                st.con.execute("INSERT INTO content (ref, text) VALUES (?,?)", (f"msg:{m['id']}", text))
            st.con.executemany("INSERT OR IGNORE INTO attachments VALUES (?,?,?,?)", atts)
            st.con.execute("UPDATE messages SET body_done=1, in_repo=1 WHERE id=?", (m["id"],))
            st.con.commit()
            st.done += 1
            st._beat()
        if route == "staged":
            os.remove(src)  # our temporary copy; the source .eml on Note5 / Exchange is untouched
    except Exception as e:
        with st.lock:
            st.con.execute("UPDATE messages SET extra=json_set(coalesce(extra,'{}'), '$.repo_error', ?) WHERE id=?",
                           (str(e)[:300], m["id"]))
            st.con.commit()
            st.failed += 1
            st._beat()


def cmd_mail(a):
    guard()
    cleanup_parts(MAIL)
    con = connect()
    have_text = {r[0] for r in con.execute("SELECT ref FROM content WHERE ref LIKE 'msg:%'")}
    work = [(route, m) for route, m in route_msgs(con) if route in ("staged", "corpus")]
    left = {}
    for route, m in route_msgs(con):
        if route not in ("staged", "corpus"):
            left[route] = left.get(route, 0) + 1
    print(f"mail: {len(work)} to process; not available yet: {left}", flush=True)
    st = Store(con, run_start(con, "R-P8-mail", f"{len(work)} messages"))
    with ThreadPoolExecutor(a.threads) as ex:
        for f in as_completed([ex.submit(mail_one, st, route, m, have_text) for route, m in work]):
            f.result()
    st.end("mail")


# ---------- P9


def cmd_verify(a):
    import random
    con = connect()
    bad = []
    left = con.execute("SELECT count(*) FROM items WHERE noise_reason='' AND repo_path IS NULL "
                       "AND coalesce(extra,'') NOT LIKE '%repo_error%'").fetchone()[0]
    failed = con.execute("SELECT count(*) FROM items WHERE noise_reason='' AND repo_path IS NULL "
                         "AND extra LIKE '%repo_error%'").fetchone()[0]
    mleft = con.execute("SELECT count(*) FROM messages WHERE noise_reason='' AND coalesce(body_done,0)=0").fetchone()[0]
    blobs = con.execute("SELECT sha256, size, repo_path FROM blobs").fetchall()
    missing = [b for b in blobs if not os.path.exists(long(b[2])) or os.path.getsize(long(b[2])) != b[1]]
    parts = sum(f.endswith(".part") for _, _, fs in os.walk(long(REPO)) for f in fs)
    sample = random.sample(blobs, min(200, len(blobs)))
    rehash_bad = [b for b in sample if os.path.exists(long(b[2])) and hash_file(b[2])[0] != b[0]]
    print(f"v2 items not copied (no error) {left}, failed {failed}; messages not done {mleft}")
    print(f"blobs {len(blobs)}, missing/size wrong {len(missing)}, .part files {parts}, rehash mismatches "
          f"{len(rehash_bad)}/{len(sample)}")
    bad = left or missing or parts or rehash_bad
    cmd_report(a)
    sys.exit(1 if bad else 0)


GEXPORT = {"application/vnd.google-apps.document": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
           "application/vnd.google-apps.spreadsheet": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
           "application/vnd.google-apps.presentation": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation")}


def real_ext(path):
    import zipfile
    with open(long(path), "rb") as f:
        head = f.read(5)
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK"):
        try:
            names = zipfile.ZipFile(long(path)).namelist()
        except zipfile.BadZipFile:
            return None
        for pre, ext in (("word/", "docx"), ("xl/", "xlsx"), ("ppt/", "pptx")):
            if any(n.startswith(pre) for n in names):
                return ext
    return None


def rename_gd_exports(con):
    """gd: Google docs were stored as exports under their .gdoc/.gsheet/.gslides name: add the real extension
    (blob path and every item pointing at it)."""
    n = 0
    for old, sha in con.execute("SELECT DISTINCT repo_path, sha256 FROM items WHERE source_key LIKE 'gd:%' "
                                "AND repo_path IS NOT NULL AND lower(ext) IN ('gdoc','gsheet','gslides')").fetchall():
        if not sha or old.lower().endswith((".docx", ".xlsx", ".pptx", ".pdf")) or not os.path.exists(long(old)):
            continue
        ext = real_ext(old)
        if not ext:
            continue
        new, k = f"{old}.{ext}", 1
        while os.path.exists(long(new)):  # a real "<name>.xlsx" can sit beside the Google "<name>": never overwrite
            new, k = f"{old}~g{k}.{ext}", k + 1
        os.rename(long(old), long(new))
        con.execute("UPDATE blobs SET repo_path=? WHERE sha256=? AND repo_path=?", (new, sha, old))
        con.execute("UPDATE items SET repo_path=?, extra=CASE WHEN json_extract(extra, '$.gdoc_content')=? "
                    "THEN json_set(extra, '$.gdoc_content', ?) ELSE extra END WHERE sha256=? AND repo_path=?",
                    (new, old, new, sha, old))  # sha256 is indexed; placeholders linked to this export share it
        con.commit()
        n += 1
    return n


def cmd_gexport(a):
    """.gdoc/.gsheet/.gslides placeholders (JSON with doc_id) -> real content. A gd: row for the same doc already
    exported points the placeholder at it; otherwise Drive files.export lands a .docx/.xlsx/.pptx beside it.
    The result is extra.gdoc_content (path) on the placeholder row; failures go to extra.gdoc_error."""
    import json
    import requests
    from auth import google_creds
    guard()
    con = connect()
    rows = con.execute("SELECT id, repo_path FROM items WHERE noise_reason='' AND repo_path IS NOT NULL "
                       "AND lower(ext) IN ('gdoc','gsheet','gslides') AND source_key NOT LIKE 'gd:%' "
                       "AND json_extract(coalesce(extra,'{}'),'$.gdoc_content') IS NULL").fetchall()
    st = Store(con, run_start(con, "R-gexport", f"{len(rows)} placeholders"))
    renamed = rename_gd_exports(con)
    gd = {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT remote_id, repo_path, sha256 FROM items WHERE source_key LIKE 'gd:%' AND repo_path IS NOT NULL")}
    creds = google_creds(a.account)
    linked = 0

    def note(iid, key, val, sha=None):
        with st.lock:
            con.execute(f"UPDATE items SET extra=json_set(coalesce(extra,'{{}}'), '$.{key}', ?) WHERE id=?", (val, iid))
            if key == "gdoc_content":  # extract reads repo_path: point it at the real document, keep the placeholder
                con.execute("UPDATE items SET extra=json_set(extra, '$.placeholder_path', repo_path), repo_path=?, "
                            "sha256=coalesce(?, sha256) WHERE id=?", (val, sha, iid))
            con.commit()

    for iid, path in rows:
        try:
            doc = json.loads(open(long(path), encoding="utf-8").read()).get("doc_id")
        except Exception as e:
            note(iid, "gdoc_error", f"placeholder unreadable: {e}"[:300]); st.failed += 1
            continue
        if doc in gd:
            note(iid, "gdoc_content", gd[doc][0], gd[doc][1]); linked += 1
            continue
        try:
            if not creds.valid:
                creds = google_creds(a.account)
            h = {"Authorization": f"Bearer {creds.token}"}
            meta = requests.get(f"https://www.googleapis.com/drive/v3/files/{doc}",
                                params={"fields": "mimeType", "supportsAllDrives": "true"}, headers=h, timeout=60)
            if meta.status_code != 200:
                raise RuntimeError(f"meta {meta.status_code} {meta.text[:150]}")
            ext, mime = GEXPORT.get(meta.json()["mimeType"], (None, None))
            if not ext:
                raise RuntimeError(f"no export for {meta.json()['mimeType']}")
            r = requests.get(f"https://www.googleapis.com/drive/v3/files/{doc}/export", params={"mimeType": mime},
                             headers=h, timeout=300)
            if r.status_code != 200:
                raise RuntimeError(f"export {r.status_code} {r.text[:150]}")
            final = f"{path}.{ext}"
            part = final + ".part"
            with open(long(part), "wb") as o:
                o.write(r.content)
            sha = hashlib.sha256(r.content).hexdigest()
            have = st.place("gexport", iid, sha, len(r.content), part, final)
            note(iid, "gdoc_content", have, sha)
            st.done += 1
        except Exception as e:
            note(iid, "gdoc_error", str(e)[:300]); st.failed += 1
    print(f"gexport: {renamed} gd: exports renamed to their real extension; {len(rows)} placeholders, {linked} linked to an exported gd: copy, {st.done} exported, "
          f"{st.failed} failed", flush=True)
    st.end("gexport")


def cmd_repair_gd_clash(a):
    """Undo rename_gd_exports overwrites (before the clash check): where two blobs share a path, the file there is
    the Google export. Move it to a free name, then drop the overwritten blob and re-queue its items to be copied."""
    con = connect()
    lost = 0
    for path, in con.execute("SELECT repo_path FROM blobs GROUP BY repo_path HAVING count(*) > 1").fetchall():
        if not os.path.exists(long(path)):
            continue
        size = os.path.getsize(long(path))
        bs = con.execute("SELECT sha256, size FROM blobs WHERE repo_path=?", (path,)).fetchall()
        live = [b for b in bs if b[1] == size and hash_file(path)[0] == b[0]]
        if len(live) != 1:
            print(f"skip (unclear): {path}", flush=True)
            continue
        stem, ext = os.path.splitext(path)
        new, k = f"{stem}~g1{ext}", 2
        while os.path.exists(long(new)):
            new, k = f"{stem}~g{k}{ext}", k + 1
        os.rename(long(path), long(new))
        sha = live[0][0]
        con.execute("UPDATE blobs SET repo_path=? WHERE sha256=?", (new, sha))
        con.execute("UPDATE items SET repo_path=? WHERE sha256=? AND repo_path=?", (new, sha, path))
        con.execute("UPDATE items SET extra=json_set(extra, '$.gdoc_content', ?) WHERE sha256=? "
                    "AND json_extract(extra, '$.gdoc_content')=?", (new, sha, path))
        for b in bs:
            if b[0] != sha:
                con.execute("DELETE FROM blobs WHERE sha256=?", (b[0],))
                con.execute("UPDATE items SET repo_path=NULL, in_repo=0 WHERE sha256=?", (b[0],))
                lost += 1
        con.commit()
    print(f"repair-gd-clash: {lost} overwritten blobs re-queued; run mark, cloud --files-only, copy, verify", flush=True)


def cmd_repair_att(a):
    """Attachment blobs overwritten by a same-name sibling (pre-fix naming): drop the blob row and send one
    holding message back through mail (D: corpus), note5 or cloud, which re-extract it under a unique name."""
    con = connect()
    bad = [r[0] for r in con.execute("SELECT sha256, size, repo_path FROM blobs WHERE first_kind='att'")
           if not os.path.exists(long(r[2])) or os.path.getsize(long(r[2])) != r[1]]
    redo = set()
    for sha in bad:
        ms = con.execute("SELECT m.id, m.eml_path, m.remote_id FROM attachments a JOIN messages m ON m.id=a.msg_id "
                         "WHERE a.sha256=? AND m.noise_reason=''", (sha,)).fetchall()
        pick = (next((m for m in ms if (m[1] or "").upper().startswith("D:") and os.path.exists(long(m[1]))), None)
                or next((m for m in ms if (m[1] or "").upper().startswith("C:")), None)
                or next((m for m in ms if m[2]), None))
        if pick:
            redo.add(pick[0])
    con.executemany("DELETE FROM blobs WHERE sha256=?", [(s,) for s in bad])
    con.executemany("UPDATE messages SET body_done=0, in_repo=0 WHERE id=?", [(i,) for i in redo])
    con.commit()
    print(f"repair-att: {len(bad)} bad blobs dropped, {len(redo)} messages sent back; "
          f"run mail, note5, cloud, mail, verify", flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("backup", "migrate", "nas-walk", "mark", "report", "verify", "repair-att", "repair-gd-clash"):
        sub.add_parser(c)
    p = sub.add_parser("mail-delta")
    p.add_argument("--since", default="2026-11-25")
    p.add_argument("--mailbox", help="only this mailbox (e.g. a newly added one, with an old --since)")
    p = sub.add_parser("copy")
    p.add_argument("route", choices=["corpus", "nas"])
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--threads", type=int, default=8)
    p = sub.add_parser("note5")
    p.add_argument("--batch", type=int, default=20000)
    p.add_argument("--rounds", type=int, default=50)
    p = sub.add_parser("cloud")
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--files-only", action="store_true", help="skip Exchange mail (another lane owns it)")
    p.add_argument("--mail-only", action="store_true", help="only Exchange mail (another lane owns the files)")
    sub.add_parser("gexport").add_argument("--account", default="infonova")
    p = sub.add_parser("mail")
    p.add_argument("--threads", type=int, default=8)
    a = ap.parse_args()
    globals()["cmd_" + a.cmd.replace("-", "_")](a)


if __name__ == "__main__":
    main()
