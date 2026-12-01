"""kas/browse.py: read-only corpus browser on a temp DB (FTS5 + items + describe). Network: 127.0.0.1 only.
Runs with pytest or `python tests/test_browse.py`."""
import hashlib
import re
import sqlite3
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kas"))
import browse  # noqa: E402


def _db(tmp):
    db = Path(tmp) / "kas.db"
    con = sqlite3.connect(db)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE VIRTUAL TABLE content USING fts5(ref, text, lang UNINDEXED, ocr UNINDEXED)")
    con.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, source_key TEXT, name TEXT, client TEXT, "
                "modified TEXT, local_path TEXT, vec BLOB)")
    con.execute("CREATE TABLE describe (ref TEXT PRIMARY KEY, summary TEXT)")
    for i in range(1, 31):
        src = "curseduca:a" if i % 2 else "curseduca:b"
        con.execute("INSERT INTO items VALUES (?,?,?,?,?,?,?)",
                    (i, src, f"Aula {i}", "cli" if i < 5 else None, f"2026-11-{i:02d}",
                     rf"C:\corpus\media\transcripts\{i}.txt", b"\0" * 8))
        word = "desocupação do imóvel" if i in (3, 4) else "leilão judicial"
        con.execute("INSERT INTO content VALUES (?,?,?,?)", (f"item:{i}", f"texto da aula {i}: {word} <b>x</b>", "pt", 0))
    con.execute("INSERT INTO describe VALUES ('item:3', 'Resumo da aula 3')")
    con.commit()
    con.close()
    return db


def _serve(db):
    srv = browse.make_server(str(db), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.read().decode("utf-8")


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_pages_search_item_filters_and_readonly():
    with tempfile.TemporaryDirectory() as tmp:
        db = _db(tmp)
        before = _sha(db)
        srv, base = _serve(db)
        try:
            st, home = _get(base + "/")
            assert st == 200 and "items" in home and "content" in home and "content_data" not in home
            st, s = _get(base + "/search?q=" + quote("desocupação"))
            assert st == 200 and "item:3" in s and "item:4" in s and "item:5" not in s
            assert "<mark>desocupação</mark>" in s and "&lt;b&gt;x&lt;/b&gt;" in s and "<b>x</b>" not in s
            assert re.search(r"2 hits on this page in \d+\.\d+ s", s)
            st, s = _get(base + "/search?q=" + quote("desocupação") + "&source_key=" + quote("curseduca:a"))
            assert "item:3" in s and "item:4" not in s
            st, s = _get(base + '/search?q=' + quote('leilão" OR (x'))  # FTS syntax in user input is harmless
            assert st == 200
            st, it = _get(base + "/item?ref=item:3")
            assert st == 200 and "Resumo da aula 3" in it and r"C:\corpus\media\transcripts\3.txt" in it
            assert "desocupação do imóvel" in it and "blob 8 bytes" in it
            st, t = _get(base + "/table?name=items&client=cli")
            assert "4 rows" in t
            st, t = _get(base + "/table?name=items&page=2")
            assert "30 rows" in t and "page 2" in t
            st, t = _get(base + "/table?name=" + quote("items; DROP TABLE items"))
            assert "No such table" in t
            st, pp = _get(base + "/people")
            assert "no people table" in pp
        finally:
            srv.shutdown()
            srv.server_close()
        assert _sha(db) == before  # nothing written


def test_no_connection_left_open_after_20_requests():
    with tempfile.TemporaryDirectory() as tmp:
        db = _db(tmp)
        srv, base = _serve(db)
        try:
            for i in range(20):
                _get(base + ("/search?q=leil%C3%A3o" if i % 2 else f"/item?ref=item:{i + 1}"))
            assert browse.OPEN["n"] == 0
        finally:
            srv.shutdown()
            srv.server_close()


def test_source_has_no_writing_sql_and_no_immutable():
    src = (ROOT / "kas" / "browse.py").read_text(encoding="utf-8")
    assert not re.search(r"insert|update|delete|create|immutable", src, re.I)
    assert "mode=ro" in src and '"127.0.0.1"' in src


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
