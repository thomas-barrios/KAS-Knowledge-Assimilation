"""Source assimilation standard (ARCHITECTURE.md § Source assimilation standard): shared calls every source uses.

  assimilate.py registry   one source_system row per source system, counts refreshed from items/messages/<prefix>_*
  assimilate.py backfill   items.system = source_key prefix (batched); company defaults to infonova

Library use:
  con = assimilate.connect()
  assimilate.system(con, "omie", company="infonova", kind="erp-api", tool="tools/omie/omie.py", prefix="omie")
  with assimilate.run(con, "omie-extract", "infonova") as r: ...; r.done += n
  assimilate.upsert(con, "omie_clientes", rows, key=("company", "codigo_cliente_omie"))
  assimilate.register_files(con, "omie:infonova", files, company="infonova")
"""
import json
import socket
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import db  # noqa: E402

COMPANIES = ("infonova", "plenty", "learning")  # KAS: corpus name
from config import RAW as DATA  # noqa: E402

REGISTRY = """
CREATE TABLE IF NOT EXISTS source_system (
    system TEXT NOT NULL,           -- source_key prefix: sp, od, gd, nas, Note5, filelist, legacy, mail, omie, youtube ...
    company TEXT NOT NULL,          -- infonova | plenty
    kind TEXT,                      -- file-store | mailbox | erp-api | ads-api | db-dump | media
    tool TEXT,                      -- script that assimilates it
    prefix TEXT,                    -- structured tables <prefix>_*
    stage_dir TEXT,                 -- raw staging under D:\\Projects\\data\\<source>
    cursor TEXT,                    -- incremental cursor (delta token, last modified, last date)
    items INTEGER, messages INTEGER, records INTEGER, in_repo INTEGER,
    last_run_at TEXT, notes TEXT,
    PRIMARY KEY (system, company)
);
CREATE TRIGGER IF NOT EXISTS items_system_default AFTER INSERT ON items WHEN NEW.system IS NULL BEGIN
    UPDATE items SET system = CASE WHEN instr(NEW.source_key, ':') > 0
        THEN substr(NEW.source_key, 1, instr(NEW.source_key, ':') - 1) ELSE NEW.source_key END WHERE id = NEW.id;
END;
"""


def connect():
    con = db.connect()
    con.executescript(REGISTRY)
    return con


def system(con, system, company="infonova", **fields):
    if company not in COMPANIES:
        raise ValueError(f"company must be one of {COMPANIES}: {company}")
    cols = ["system", "company", *fields]
    upd = ", ".join(f"{c}=excluded.{c}" for c in fields) or "system=excluded.system"
    con.execute(f"INSERT INTO source_system ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) "
                f"ON CONFLICT (system, company) DO UPDATE SET {upd}", [system, company, *fields.values()])
    con.commit()


class _Run:
    def __init__(self, con, rid):
        self.con, self.id, self.done, self.failed, self.notes = con, rid, 0, 0, None

    def beat(self, end=False):
        self.con.execute("UPDATE runs SET heartbeat_at=?, done=?, failed=?, notes=COALESCE(?, notes), ended_at=? "
                         "WHERE id=?", (db.now(), self.done, self.failed, self.notes, db.now() if end else None,
                                        self.id))
        self.con.commit()


@contextmanager
def run(con, step, company="infonova", notes=""):
    """runs row per run; step '<system>-<stage>', notes carry company."""
    rid = con.execute("INSERT INTO runs (step, machine, started_at, heartbeat_at, notes) VALUES (?,?,?,?,?)",
                      (step, socket.gethostname(), db.now(), db.now(), f"company={company} {notes}".strip())).lastrowid
    con.commit()
    r = _Run(con, rid)
    try:
        yield r
    except BaseException as e:
        r.failed += 1
        r.notes = f"company={company} error: {str(e)[:300]}"
        r.beat(end=True)
        raise
    r.beat(end=True)


def _cols(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def upsert(con, table, rows, key):
    """Idempotent load of structured records into a <prefix>_* table. Scalar fields become columns (added on first
    sight), nested values are stored as JSON text; `raw` keeps the whole record. Primary key = key (tuple)."""
    rows = list(rows)
    if not rows:
        return 0
    flat = []
    for r in rows:
        f = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in r.items()}
        f["raw"] = json.dumps(r, ensure_ascii=False)
        f["loaded_at"] = db.now()
        flat.append(f)
    cols = list(dict.fromkeys(c for f in flat for c in f))
    if not _cols(con, table):
        decl = ", ".join(f'"{c}"' for c in cols)
        con.execute(f'CREATE TABLE "{table}" ({decl}, PRIMARY KEY ({", ".join(key)}))')
    else:
        for c in cols:
            if c not in _cols(con, table):
                con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{c}"')
    upd = ", ".join(f'"{c}"=excluded."{c}"' for c in cols if c not in key)
    con.executemany(f'INSERT INTO "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)}) '
                    f'VALUES ({", ".join("?" * len(cols))}) ON CONFLICT ({", ".join(key)}) DO UPDATE SET {upd}',
                    [[f.get(c) for c in cols] for f in flat])
    con.commit()
    return len(flat)


def register_files(con, source_key, files, company="infonova", status="fetched"):
    """files: dicts with path (unique within source_key), local_path, name, size, modified, remote_id, web_url, extra.
    Registered rows are picked up by repo.py copy corpus -> sha256/dedup/in_repo, then repo.py mark."""
    n = 0
    for f in files:
        p = Path(f.get("local_path") or f["path"])
        con.execute(
            "INSERT INTO items (source_key, path, name, ext, size, modified, remote_id, web_url, local_path, status, "
            "company, system, extra, noise_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'') ON CONFLICT (source_key, path) DO UPDATE SET "
            "size=excluded.size, modified=excluded.modified, local_path=excluded.local_path, extra=excluded.extra, "
            "company=excluded.company, system=excluded.system",
            (source_key, f["path"], f.get("name") or p.name, Path(f.get("name") or p.name).suffix.lstrip(".").lower(), f.get("size"),
             f.get("modified"), f.get("remote_id"), f.get("web_url"), f.get("local_path"), status, company,
             source_key.split(":", 1)[0],
             json.dumps(f["extra"], ensure_ascii=False) if f.get("extra") else None))
        n += 1
    con.commit()
    return n


# ---------- retrofit: registry of every existing source system

EXISTING = {  # system -> (kind, tool, prefix, stage_dir, notes)
    "sp": ("file-store", "tools/index/list_sp.py + repo.py cloud", None, None, "SharePoint libraries (Graph delta)"),
    "od": ("file-store", "tools/index/list_sp.py + repo.py cloud", None, None, "OneDrive per user"),
    "gd": ("file-store", "tools/index/list_gdrive.py + fetch_gdrive.py", None, None, "Google Drive (rclone)"),
    "nas": ("file-store", "repo.py nas-walk / copy nas", None, None, "WD MyCloud shares, stat-only walk"),
    "Note5": ("file-store", "tools/index/list_local.py + repo.py note5", None, None, "Note5 local copies"),
    "filelist": ("file-store", "tools/index/import_legacy.py", None, None, "older exported file lists (inventory only)"),
    "legacy": ("db-dump", "tools/index/legacy_admin.py", "adm", r"D:\Projects\data\legacy-admin",
               "admin.infonova.com.br FTP + MSSQL dump"),
    "mail": ("mailbox", "tools/index/list_mail.py + repo.py mail-delta/mail", None, None,
             "Exchange mailboxes (Graph); messages table, attachments in repo"),
    "youtube": ("media", "tools/youtube/*.py", None, r"D:\Projects\data\youtube",
                "Takeout videos -> audio/transcripts/keyframes; not yet registered as items (follow-up)"),
    "omie": ("erp-api", "tools/omie/omie.py", "omie", r"D:\Projects\data\omie", "Omie ERP REST API, read-only"),
    "googleads": ("ads-api", "tools/ads/google_ads.py", "gads", r"D:\Projects\data\googleads",
                  "Google Ads API v23 GAQL read-only; 5397996644 + 9348248706"),
    "meta": ("ads-api", "tools/ads/meta_ads.py", "meta", r"D:\Projects\data\meta",
             "Meta Marketing API v21 read-only (ads_read); act_1818474911789587"),
}


def register_stage(con, source_key, root, pattern="*.json", company="infonova"):
    """Raw staged export files (JSON/CSV pages) -> items rows, so repo.py copy corpus puts them in the repo."""
    import datetime as _dt
    root = Path(root)
    files = [{"path": p.relative_to(root).as_posix(), "local_path": str(p), "size": p.stat().st_size,
              "modified": _dt.datetime.fromtimestamp(p.stat().st_mtime, _dt.timezone.utc).isoformat(timespec="seconds")}
             for p in sorted(root.rglob(pattern)) if p.is_file()]
    return register_files(con, source_key, files, company=company)


def cmd_registry():
    con = connect()
    items = {}
    for r in con.execute("SELECT CASE WHEN instr(source_key, ':') > 0 THEN substr(source_key, 1, instr(source_key, ':') - 1)"
                         " ELSE source_key END p, company, count(*), sum(in_repo) FROM items GROUP BY p, company"):
        items[(r[0], r[1])] = (r[2], r[3] or 0)
    msgs = {r[0]: (r[1], r[2] or 0) for r in con.execute(
        "SELECT company, count(*), sum(in_repo) FROM messages GROUP BY company")}
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for sysname, (kind, tool, prefix, stage, notes) in EXISTING.items():
        for co in COMPANIES:
            n_items, n_repo = items.get((sysname, co), (0, 0))
            n_msgs = 0
            if sysname == "mail":
                n_msgs, n_repo = msgs.get(co, (0, 0))
            recs = 0
            if prefix:
                for t in tables:
                    if t.startswith(prefix + "_"):
                        c = _cols(con, t)
                        q = f'SELECT count(*) FROM "{t}"' + (" WHERE company=?" if "company" in c else "")
                        if "company" in c:
                            recs += con.execute(q, (co,)).fetchone()[0]
                        elif co == "infonova":
                            recs += con.execute(q).fetchone()[0]
            if not (n_items or n_msgs or recs) and not (sysname == "omie" or co == "infonova"):
                continue
            last = con.execute("SELECT max(started_at) FROM runs WHERE step LIKE ? OR step LIKE ?",
                               (f"{sysname}-%", f"%{sysname}%")).fetchone()[0]
            system(con, sysname, co, kind=kind, tool=tool, prefix=prefix, stage_dir=stage, items=n_items,
                   messages=n_msgs, records=recs, in_repo=n_repo, last_run_at=last, notes=notes)
    print(f"{'system':9} {'company':9} {'items':>9} {'messages':>9} {'records':>8} {'in_repo':>8}")
    for r in con.execute("SELECT system, company, items, messages, records, in_repo FROM source_system ORDER BY 1, 2"):
        print(f"{r[0]:9} {r[1]:9} {r[2] or 0:>9} {r[3] or 0:>9} {r[4] or 0:>8} {r[5] or 0:>8}")


def cmd_backfill(batch=50000):
    """items.system = source_key prefix, in short rowid-range transactions (live writers share the DB).
    company needs no backfill: the column default 'infonova' applies to every pre-existing row."""
    import sqlite3
    con = connect()
    hi = con.execute("SELECT max(id) FROM items").fetchone()[0] or 0
    n = 0
    for lo in range(0, hi + 1, batch):
        for attempt in range(5):
            try:
                n += con.execute(
                    "UPDATE items SET system = CASE WHEN instr(source_key, ':') > 0 "
                    "THEN substr(source_key, 1, instr(source_key, ':') - 1) ELSE source_key END "
                    "WHERE id >= ? AND id < ? AND system IS NULL", (lo, lo + batch)).rowcount
                con.commit()
                break
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or attempt == 4:
                    raise SystemExit(f"STOP at id {lo}: {e}")
                import time
                time.sleep(5)
    left = con.execute("SELECT count(*) FROM items WHERE system IS NULL OR company IS NULL").fetchone()[0]
    mleft = con.execute("SELECT count(*) FROM messages WHERE system IS NULL OR company IS NULL").fetchone()[0]
    print(f"items.system set on {n} rows; items missing system/company: {left}; messages missing: {mleft}")


if __name__ == "__main__":
    cmd = sys.argv[1:]
    if cmd == ["registry"]:
        cmd_registry()
    elif cmd == ["backfill"]:
        cmd_backfill()
    else:
        raise SystemExit(__doc__)
