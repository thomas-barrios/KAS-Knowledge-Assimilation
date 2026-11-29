import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from config import CONFIG  # noqa: E402  (KAS: was config.json)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    account TEXT,
    site TEXT,
    library TEXT,
    remote_id TEXT,
    web_url TEXT,
    access TEXT,
    error TEXT,
    delta_token TEXT,
    item_count INTEGER,
    listed_at TEXT,
    checked_at TEXT,
    UNIQUE (kind, account, site, library)
);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    source_key TEXT NOT NULL,
    source_id INTEGER REFERENCES sources(id),
    remote_id TEXT,
    path TEXT NOT NULL,
    name TEXT,
    ext TEXT,
    size INTEGER,
    modified TEXT,
    hash TEXT,
    hash_type TEXT,
    web_url TEXT,
    local_copy TEXT,
    local_path TEXT,
    status TEXT DEFAULT 'listed',
    dept TEXT, client TEXT, kind TEXT, tier INTEGER,
    dup_of INTEGER REFERENCES items(id),
    descr TEXT, descr_src TEXT, descr_at TEXT,
    extra TEXT,
    UNIQUE (source_key, path)
);
CREATE INDEX IF NOT EXISTS items_name_size ON items(name, size);
CREATE INDEX IF NOT EXISTS items_hash ON items(hash);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    message_id TEXT,
    remote_id TEXT,
    mailbox TEXT NOT NULL,
    folder TEXT,
    date TEXT,
    sender TEXT, sender_domain TEXT, to_addrs TEXT, cc_addrs TEXT,
    subject TEXT,
    has_attachments INTEGER,
    size INTEGER,
    eml_path TEXT,
    sender_class TEXT, client TEXT, tier INTEGER,
    thread TEXT,
    dup_of INTEGER REFERENCES messages(id),
    status TEXT DEFAULT 'listed',
    descr TEXT, descr_src TEXT, descr_at TEXT,
    UNIQUE (mailbox, eml_path)
);
CREATE INDEX IF NOT EXISTS messages_mid ON messages(message_id);
CREATE VIRTUAL TABLE IF NOT EXISTS content USING fts5(ref, text, lang UNINDEXED, ocr UNINDEXED);
CREATE TABLE IF NOT EXISTS describe (
    ref TEXT PRIMARY KEY,
    summary TEXT, client TEXT, key_points TEXT, gtm_value TEXT, dossier TEXT,
    model TEXT, reviewed INTEGER DEFAULT 0, at TEXT
);
CREATE TABLE IF NOT EXISTS finance (
    id INTEGER PRIMARY KEY,
    year INTEGER, month INTEGER, client TEXT, account TEXT, line TEXT, value REAL,
    source_ref TEXT, method TEXT
);
CREATE TABLE IF NOT EXISTS nodes (
    drive_id TEXT NOT NULL,
    id TEXT NOT NULL,
    parent_id TEXT,
    name TEXT,
    folder INTEGER,
    size INTEGER,
    modified TEXT,
    hash TEXT,
    web_url TEXT,
    deleted INTEGER DEFAULT 0,
    PRIMARY KEY (drive_id, id)
);
CREATE INDEX IF NOT EXISTS items_remote ON items(source_key, remote_id);
CREATE INDEX IF NOT EXISTS items_dup ON items(dup_of);
CREATE INDEX IF NOT EXISTS messages_dup ON messages(dup_of);
CREATE UNIQUE INDEX IF NOT EXISTS messages_remote ON messages(mailbox, remote_id) WHERE remote_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    step TEXT, machine TEXT, started_at TEXT, heartbeat_at TEXT, ended_at TEXT,
    done INTEGER DEFAULT 0, failed INTEGER DEFAULT 0, notes TEXT
);
"""


MIGRATIONS = [  # additive columns for DBs created before they existed
    ("messages", "client", "TEXT"),
    ("messages", "extra", "TEXT"),
    ("sources", "company", "TEXT DEFAULT 'infonova'"),  # infonova | plenty (constant default: no table rewrite)
    ("items", "company", "TEXT DEFAULT 'infonova'"),
    ("messages", "company", "TEXT DEFAULT 'infonova'"),
    ("items", "system", "TEXT"),  # source_key prefix; backfilled by assimilate.py backfill
    ("messages", "system", "TEXT DEFAULT 'mail'"),
]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=None):
    path = Path(path or os.environ.get("INDEX_DB") or CONFIG["db_path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    for table, col, decl in MIGRATIONS:
        if col not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    return con


def upsert_source(con, kind, account="", site="", library="", **fields):
    fields["checked_at"] = now()
    cols = ["kind", "account", "site", "library", *fields]
    vals = [kind, account or "", site or "", library or "", *fields.values()]
    updates = ", ".join(f"{c}=excluded.{c}" for c in fields)
    con.execute(
        f"INSERT INTO sources ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) "
        f"ON CONFLICT (kind, account, site, library) DO UPDATE SET {updates}",
        vals,
    )


if __name__ == "__main__" and sys.argv[1:] == ["init"]:
    connect().close()
    print(CONFIG["db_path"])
