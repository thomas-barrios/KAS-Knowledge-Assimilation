"""Shared helpers for step 5 (local extraction and LLM work on DCS4)."""
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSDATA = r"D:\Projects\data\tessdata"

# Tables owned by step 5 only; db.py tables are never altered.
LOCAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS extract_log (
    ref TEXT PRIMARY KEY, status TEXT, chars INTEGER, ocr INTEGER, err TEXT, secs REAL, at TEXT
);
CREATE TABLE IF NOT EXISTS shrink (
    ref TEXT PRIMARY KEY, keep INTEGER, reason TEXT, canon TEXT, text TEXT, at TEXT
);
CREATE TABLE IF NOT EXISTS embed (
    ref TEXT, chunk INTEGER, model TEXT, dim INTEGER, vec BLOB, text TEXT,
    PRIMARY KEY (ref, chunk, model)
);
CREATE INDEX IF NOT EXISTS step5_messages_thread ON messages(thread);
CREATE INDEX IF NOT EXISTS step5_attachments_sha ON attachments(sha256);
"""


def connect(path=None):
    con = db.connect(path)
    con.executescript(LOCAL_SCHEMA)
    if "company" not in {r[1] for r in con.execute("PRAGMA table_info(describe)")}:
        con.execute("ALTER TABLE describe ADD COLUMN company TEXT")  # infonova | plenty (fb, 2026-11-27)
    return con


now = db.now
_clients = None


def canonical_client(name):
    """clients.yaml canonical name (bb's classify.Clients); None if unknown, Infonova itself or empty."""
    global _clients
    if not name or not str(name).strip() or "infonova" in str(name).lower():
        return None
    if _clients is None:
        from classify import Clients
        _clients = Clients(Path(__file__).resolve().parent / "clients.yaml")
    return _clients.canonical(str(name).strip())


def parse_ref(ref):
    kind, _, key = ref.partition(":")
    return kind, key


def ref_text(con, ref):
    """Best text for a ref: shrunk text if any, else extracted content."""
    r = con.execute("SELECT text FROM shrink WHERE ref=? AND text IS NOT NULL", (ref,)).fetchone()
    if r:
        return r[0]
    r = con.execute("SELECT text FROM content WHERE ref=?", (ref,)).fetchone()
    return r[0] if r else None


def ref_texts(con, refs):
    """Bulk ref_text: one pass over shrink and one over content (a per-ref lookup on the FTS5 table scans it whole)."""
    want = set(refs)
    out = {r[0]: r[1] for r in con.execute("SELECT ref, text FROM shrink WHERE text IS NOT NULL") if r[0] in want}
    rest = want - set(out)
    if rest:
        for ref, text in con.execute("SELECT ref, text FROM content"):
            if ref in rest:
                out[ref] = text
    return out


def ref_meta(con, ref):
    kind, key = parse_ref(ref)
    if kind == "item":
        r = con.execute("SELECT path, name, modified, client, dept, kind, tier FROM items WHERE id=?", (key,)).fetchone()
        return dict(r) if r else {}
    if kind == "msg":
        r = con.execute("SELECT eml_path AS path, subject AS name, date AS modified, sender, mailbox, client, "
                        "sender_class AS classes FROM messages WHERE id=?", (key,)).fetchone()
        return dict(r) if r else {}
    if kind == "thread":
        r = con.execute("SELECT MIN(subject) AS name, MAX(date) AS modified, COUNT(*) AS n, MIN(mailbox) AS mailbox, "
                        "MAX(client) AS client, GROUP_CONCAT(DISTINCT sender_class) AS classes FROM messages WHERE thread=?", (key,)).fetchone()
        return {"path": f"thread {key}", **dict(r)} if r else {}
    if kind == "att":
        r = con.execute("SELECT MIN(a.name) AS name, MAX(m.date) AS modified, MAX(m.client) AS client, MIN(m.mailbox) AS mailbox, "
                        "GROUP_CONCAT(DISTINCT m.sender_class) AS mail_classes, MAX(m.company) AS company "  # not "classes": routes as a file
                        "FROM attachments a JOIN messages m ON m.id=a.msg_id WHERE a.sha256=?", (key,)).fetchone()
        return {"path": f"attachment {r['name']}", **dict(r)} if r and r["name"] else {}
    return {}


def work_refs(con):
    """Refs that LLM steps should process: kept by shrink, else every content ref."""
    if con.execute("SELECT 1 FROM shrink LIMIT 1").fetchone():
        return [r[0] for r in con.execute("SELECT ref FROM shrink WHERE keep=1 ORDER BY ref")]
    return [r[0] for r in con.execute("SELECT ref FROM content ORDER BY ref")]


def set_descr(con, ref, line):
    kind, key = parse_ref(ref)
    t = now()
    if kind == "item":
        con.execute("UPDATE items SET descr=?, descr_src='llm', descr_at=? WHERE id=?", (line, t, key))
    elif kind == "msg":
        con.execute("UPDATE messages SET descr=?, descr_src='llm', descr_at=? WHERE id=?", (line, t, key))
    elif kind == "thread":
        con.execute("UPDATE messages SET descr=?, descr_src='llm', descr_at=? WHERE thread=?", (line, t, key))


class Run:
    """One row in `runs`, with a heartbeat at most every `every` seconds."""

    def __init__(self, con, step, notes=None, every=15):
        self.con, self.every, self.last = con, every, 0.0
        self.done = self.failed = 0
        cur = con.execute(
            "INSERT INTO runs (step, machine, started_at, heartbeat_at, notes) VALUES (?,?,?,?,?)",
            (step, socket.gethostname(), now(), now(), notes),
        )
        self.id = cur.lastrowid
        con.commit()

    def beat(self, done=0, failed=0, notes=None, force=False):
        self.done += done
        self.failed += failed
        if force or time.monotonic() - self.last >= self.every:
            self.con.execute(
                "UPDATE runs SET heartbeat_at=?, done=?, failed=?, notes=COALESCE(?, notes) WHERE id=?",
                (now(), self.done, self.failed, notes, self.id),
            )
            self.con.commit()
            self.last = time.monotonic()

    def end(self, notes=None):
        self.con.execute(
            "UPDATE runs SET heartbeat_at=?, ended_at=?, done=?, failed=?, notes=COALESCE(?, notes) WHERE id=?",
            (now(), now(), self.done, self.failed, notes, self.id),
        )
        self.con.commit()


_tls = threading.local()


def ollama(path, payload, timeout=900):
    # One keep-alive session per thread: a new TCP connection per call left thousands of
    # TIME_WAIT ports on 11434 and exhausted the ephemeral range on 2026-11-25.
    s = getattr(_tls, "s", None)
    if s is None:
        import requests
        s = _tls.s = requests.Session()
    r = s.post(f"{OLLAMA}{path}", json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()


def chat_json(model, system, user, schema, num_ctx=8192, temperature=0.2, num_predict=2500, keep_alive="30m"):
    res = ollama("/api/chat", {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "format": schema,
        "stream": False,
        "think": False,
        "keep_alive": keep_alive,
        "options": {"num_ctx": num_ctx, "temperature": temperature, "num_predict": num_predict},
    })
    return json.loads(res["message"]["content"]), res


def chat_text(model, system, user, num_ctx=16384, temperature=0.3):
    res = ollama("/api/chat", {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "options": {"num_ctx": num_ctx, "temperature": temperature},
    }, timeout=3600)
    return res["message"]["content"], res
