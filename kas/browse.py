"""Read-only corpus browser: one small web page over a kas.db, stdlib only.

  python kas/browse.py --db C:\\KAS-Corpus\\ROI-Investimentos\\Smart-Leiloes\\kas.db [--port 7790]

Serves http://127.0.0.1:<port>/ (loopback only). The DB is opened per request with `file:<path>?mode=ro` plus
`PRAGMA query_only=1` and closed at the end of the request (short reads only, so the queue's WAL
checkpoints are never pinned). Pages:
  /                 tables with row counts, search box
  /search?q=..      full-text search over every FTS5 table (bm25 order, snippets, time taken), paging,
                    filters on items columns like source/client/date when the hits are `item:<id>` refs
  /item?ref=item:N  one item: text, metadata (local_path ...), description when a `describe` row exists
  /table?name=T     any table, paged, with filters on columns named like source/date/sender/client/company/kind
  /row?name=T&rowid=N  one row of any table
  /people           a people/persons/contacts table when one exists
Plain HTML, no JS. This file must never hold SQL that changes data (tests grep for it).
"""
import argparse
import html
import re
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

PAGE = 25
FILTER_COLS = re.compile(r"source|date|sender|client|company|kind|ext|system|status|mailbox", re.I)
PEOPLE = ("people", "persons", "contacts")
SNIP_A, SNIP_B = "\x02", "\x03"
OPEN = {"n": 0}  # connections open right now (tests check it returns to 0)
_LOCK = threading.Lock()
OPEN = {"n": 0}  # connections open right now (tests check it returns to 0)
_LOCK = threading.Lock()

CSS = """body{font:14px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:12px 16px;color:#222}
a{color:#0645ad;text-decoration:none}a:hover{text-decoration:underline}
nav{margin-bottom:10px}nav a{margin-right:14px}input[type=text]{width:420px;max-width:70%}
table{border-collapse:collapse;width:100%;margin:8px 0}td,th{border-bottom:1px solid #ddd;padding:4px 6px;
text-align:left;vertical-align:top}th{background:#f4f4f4}mark{background:#ffe066}
pre{white-space:pre-wrap;background:#fafafa;border:1px solid #eee;padding:10px}.muted{color:#777}
.hit{margin:10px 0;padding-bottom:8px;border-bottom:1px solid #eee}form.f select{margin-right:6px}"""


def esc(v):
    return html.escape("" if v is None else str(v))


def connect(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10, check_same_thread=False)
    with _LOCK:
        OPEN["n"] += 1
    con.execute("PRAGMA query_only=1")
    return con


def limited(con, secs, sql, args=()):
    """Run one read with a time cap (big DBs, e.g. an 11 GB index). Returns the rows, or None when cut off."""
    end = time.perf_counter() + secs
    con.set_progress_handler(lambda: 1 if time.perf_counter() > end else 0, 20000)
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.OperationalError as e:
        if "interrupt" in str(e):
            return None
        raise
    finally:
        con.set_progress_handler(None, 0)


def approx_rows(con, t):
    """Row count without scanning: max(rowid) for rowid tables (fast), '?' otherwise."""
    try:
        r = limited(con, 0.5, f"SELECT max(rowid) FROM {qi(t)}")
    except sqlite3.Error:
        return "?"
    return "?" if not r or r[0][0] is None else f"≤ {r[0][0]}"


def ref_match(ref):
    """FTS query that finds one ref through the index: `ref : "item 3"` (then checked with ref = ?)."""
    toks = [t for t in re.split(r"[^\w]+", ref) if t]
    return "ref : " + '"' + " ".join(toks).replace('"', '""') + '"' if toks else None


def close(con):
    con.close()
    with _LOCK:
        OPEN["n"] -= 1


def qi(name):
    """Quote an identifier taken from sqlite_master (never from the user without a lookup)."""
    return '"' + name.replace('"', '""') + '"'


def schema(con):
    """{table: [columns]} for plain tables, plus the list of FTS5 tables (shadow tables left out)."""
    rows = con.execute("SELECT name, sql FROM sqlite_master WHERE type IN ('table','view') "
                       "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    fts = [n for n, s in rows if s and re.search(r"using\s+fts5", s, re.I)]
    shadow = {f"{f}_{x}" for f in fts for x in ("data", "idx", "content", "docsize", "config")}
    tables = {n: [c[1] for c in con.execute(f"PRAGMA table_info({qi(n)})")] for n, _ in rows if n not in shadow}
    return tables, fts


def fts_query(q):
    """User words -> a safe FTS5 query: each word quoted (AND). No FTS syntax errors from user input."""
    words = [w for w in re.split(r"\s+", q.strip()) if w]
    return " ".join('"' + w.replace('"', '""') + '"' for w in words)


def cell(v, limit=200):
    if isinstance(v, bytes):
        return f'<span class="muted">&lt;blob {len(v)} bytes&gt;</span>'
    s = "" if v is None else str(v)
    return esc(s if len(s) <= limit else s[:limit] + " …")


def pager(path, params, page, n_on_page):
    out = []
    if page > 1:
        out.append(f'<a href="{path}?{urlencode({**params, "page": page - 1})}">« prev</a>')
    if n_on_page == PAGE:
        out.append(f'<a href="{path}?{urlencode({**params, "page": page + 1})}">next »</a>')
    return f"<p>page {page} &nbsp; {' &nbsp; '.join(out)}</p>"


def item_id(ref):
    m = re.fullmatch(r"item:(\d+)", ref or "")
    return int(m.group(1)) if m else None


def filter_form(con, table, cols, params, action, hidden=None):
    """Dropdowns for filter-like columns with <= 200 distinct values; a text box otherwise."""
    parts, budget = [], time.perf_counter() + 0.8  # dropdowns only while cheap (big tables get text boxes)
    for c in cols:
        if not FILTER_COLS.search(c):
            continue
        cur = params.get(c, "")
        vals = None
        left = budget - time.perf_counter()
        if left > 0.05 and not re.search(r"date|modified", c, re.I):
            vals = limited(con, left, f"SELECT {qi(c)}, COUNT(*) FROM {qi(table)} GROUP BY 1 ORDER BY 2 DESC LIMIT 201")
            if vals is not None and len(vals) > 200:
                vals = None
        if vals is not None and not vals:
            continue
        if vals:
            opts = "".join(f'<option value="{esc(v)}"{" selected" if str(v) == cur else ""}>{esc(v)} ({k})</option>'
                           for v, k in vals)
            parts.append(f'{esc(c)} <select name="{esc(c)}"><option value="">any</option>{opts}</select>')
        else:
            parts.append(f'{esc(c)} <input name="{esc(c)}" value="{esc(cur)}" size="12" placeholder="starts with">')
    if not parts:
        return ""
    hid = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in (hidden or {}).items())
    return f'<form class="f" action="{action}">{hid}{" ".join(parts)} <button>filter</button></form>'


def where_filters(cols, params):
    """WHERE parts + args for the filter columns present in params. Dates/free text match as a prefix."""
    sql, args = [], []
    for c in cols:
        v = params.get(c, "")
        if v == "" or not FILTER_COLS.search(c):
            continue
        sql.append(f"CAST({qi(c)} AS TEXT) LIKE ?")
        args.append(v.replace("%", r"\%").replace("_", r"\_") + "%")
    return [s + r" ESCAPE '\'" for s in sql], args


class App:
    def __init__(self, db):
        self.db = db

    def page(self, title, body, con=None):
        nav = '<a href="/">tables</a><a href="/search">search</a>'
        if con is not None and any(t in schema(con)[0] for t in PEOPLE):
            nav += '<a href="/people">people</a>'
        return (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' "
                f"content='width=device-width,initial-scale=1'><title>{esc(title)} · KAS browse</title>"
                f"<style>{CSS}</style></head><body><nav><b>KAS</b> &nbsp; {nav}"
                f"<span class='muted'> &nbsp; {esc(self.db)} (read-only)</span></nav>"
                f"<h2>{esc(title)}</h2>{body}</body></html>")

    def search_box(self, q=""):
        return (f'<form action="/search"><input type="text" name="q" value="{esc(q)}" autofocus '
                f'placeholder="search the full text"> <button>search</button></form>')

    def home(self, con, p):
        tables, fts = schema(con)
        rows = "".join(f'<tr><td><a href="/table?{urlencode({"name": t})}">{esc(t)}</a>'
                       f'{" <span class=muted>(full text)</span>" if t in fts else ""}</td>'
                       f'<td>{approx_rows(con, t)}</td>'
                       f'<td class="muted">{esc(", ".join(cols))}</td></tr>' for t, cols in tables.items())
        return self.page("Corpus", self.search_box() + f"<table><tr><th>table</th><th>rows</th><th>columns</th>"
                                                       f"</tr>{rows}</table>", con)

    def search(self, con, p):
        q, page = p.get("q", ""), max(1, int(p.get("page", "1") or 1))
        tables, fts = schema(con)
        body = self.search_box(q)
        if "items" in tables:
            body += filter_form(con, "items", ["source_key", "client", "company", "kind", "ext", "modified"],
                                p, "/search", {"q": q})
        if not q.strip():
            return self.page("Search", body + "<p class=muted>Type words; all must appear.</p>", con)
        t0 = time.perf_counter()
        hits = []
        fsql, fargs = where_filters(["source_key", "client", "company", "kind", "ext", "modified"], p)
        for t in fts:
            cols = [c[1] for c in con.execute(f"PRAGMA table_info({qi(t)})")]
            ref = "ref" if "ref" in cols else None
            textcol = cols.index("text") if "text" in cols else (1 if ref and len(cols) > 1 else 0)
            extra, args = "", [fts_query(q)]
            if fsql and ref and "items" in tables:
                extra = (" AND ref IN (SELECT 'item:' || id FROM items WHERE " + " AND ".join(fsql) + ")")
                args += fargs
            sel = f"{qi(ref)}" if ref else "rowid"
            sql = (f"SELECT rowid, {sel}, snippet({qi(t)}, {textcol}, ?, ?, ' … ', 14) FROM {qi(t)} "
                   f"WHERE {qi(t)} MATCH ?{extra} ORDER BY rank LIMIT ? OFFSET ?")
            rows = limited(con, 15, sql, [SNIP_A, SNIP_B, *args, PAGE, (page - 1) * PAGE])
            if rows is None:
                body += f"<p>Search in {esc(t)} stopped after 15 s: add more words.</p>"
                rows = []
            hits += [(t, rowid, r, snip) for rowid, r, snip in rows]
        ms = time.perf_counter() - t0
        out = []
        for t, rowid, r, snip in hits:
            iid = item_id(r)
            title, link = r, f"/row?{urlencode({'name': t, 'rowid': rowid})}"
            if iid is not None and "items" in tables:
                row = con.execute("SELECT name, source_key, client FROM items WHERE id=?", (iid,)).fetchone()
                link = f"/item?{urlencode({'ref': r})}"
                if row:
                    title = f"{row[0]}  ·  {row[1] or ''}{'  ·  ' + row[2] if row[2] else ''}"
            s = esc(snip).replace(SNIP_A, "<mark>").replace(SNIP_B, "</mark>")
            out.append(f'<div class="hit"><a href="{link}"><b>{esc(title)}</b></a> '
                       f'<span class="muted">{esc(r)}</span><br>{s}</div>')
        body += f"<p class=muted>{len(hits)} hits on this page in {ms:.3f} s</p>" + "".join(out)
        body += pager("/search", {k: v for k, v in p.items() if k != "page"}, page, len(hits))
        return self.page(f"Search: {q}", body, con)

    def item(self, con, p):
        ref = p.get("ref", "")
        iid = item_id(ref)
        tables, fts = schema(con)
        body = ""
        if iid is not None and "items" in tables:
            cur = con.execute("SELECT * FROM items WHERE id=?", (iid,))
            row = cur.fetchone()
            if row:
                cols = [d[0] for d in cur.description]
                body += "<table>" + "".join(f"<tr><th>{esc(c)}</th><td>{cell(v, 2000)}</td></tr>"
                                            for c, v in zip(cols, row) if v not in (None, "")) + "</table>"
        if "describe" in tables:
            cur = con.execute("SELECT * FROM describe WHERE ref=?", (ref,))
            row = cur.fetchone()
            if row:
                cols = [d[0] for d in cur.description]
                body += "<h3>Description</h3><table>" + "".join(
                    f"<tr><th>{esc(c)}</th><td>{cell(v, 20000)}</td></tr>"
                    for c, v in zip(cols, row) if v not in (None, "")) + "</table>"
        for t in fts:
            cols = [c[1] for c in con.execute(f"PRAGMA table_info({qi(t)})")]
            m = ref_match(ref)
            if "ref" in cols and "text" in cols and m:
                for (text,) in limited(con, 10, f"SELECT text FROM {qi(t)} WHERE {qi(t)} MATCH ? AND ref=?",
                                       (m, ref)) or []:
                    body += f"<h3>Text ({len(text or '')} chars)</h3><pre>{esc(text)}</pre>"
        return self.page(ref or "item", body or "<p>Not found.</p>", con)

    def table(self, con, p):
        tables, _ = schema(con)
        name = p.get("name", "")
        if name not in tables:
            return self.page("Unknown table", "<p>No such table.</p>", con)
        cols, page = tables[name], max(1, int(p.get("page", "1") or 1))
        fsql, fargs = where_filters(cols, p)
        where = (" WHERE " + " AND ".join(fsql)) if fsql else ""
        cnt = limited(con, 2, f"SELECT COUNT(*) FROM {qi(name)}{where}", fargs)
        n = cnt[0][0] if cnt else "many (count stopped after 2 s)"
        rows = limited(con, 15, f"SELECT rowid, * FROM {qi(name)}{where} LIMIT ? OFFSET ?",
                       [*fargs, PAGE, (page - 1) * PAGE])
        if rows is None:
            return self.page(name, "<p>Listing stopped after 15 s: use a narrower filter.</p>", con)
        head = "<tr><th></th>" + "".join(f"<th>{esc(c)}</th>" for c in cols) + "</tr>"
        body_rows = "".join(
            f'<tr><td><a href="/row?{urlencode({"name": name, "rowid": r[0]})}">open</a></td>'
            + "".join(f"<td>{cell(v)}</td>" for v in r[1:]) + "</tr>" for r in rows)
        body = filter_form(con, name, cols, p, "/table", {"name": name})
        body += f"<p class=muted>{n} rows</p><div style='overflow-x:auto'><table>{head}{body_rows}</table></div>"
        body += pager("/table", {k: v for k, v in p.items() if k != "page"}, page, len(rows))
        return self.page(name, body, con)

    def row(self, con, p):
        tables, _ = schema(con)
        name = p.get("name", "")
        if name not in tables:
            return self.page("Unknown table", "<p>No such table.</p>", con)
        cur = con.execute(f"SELECT * FROM {qi(name)} WHERE rowid=?", (p.get("rowid", ""),))
        row = cur.fetchone()
        if not row:
            return self.page(name, "<p>Not found.</p>", con)
        cols = [d[0] for d in cur.description]
        ref = dict(zip(cols, row)).get("ref")
        link = f'<p><a href="/item?{urlencode({"ref": ref})}">open as item</a></p>' if item_id(ref) else ""
        body = link + "<table>" + "".join(f"<tr><th>{esc(c)}</th><td>{cell(v, 20000)}</td></tr>"
                                          for c, v in zip(cols, row)) + "</table>"
        return self.page(f"{name} row {p.get('rowid')}", body, con)

    def people(self, con, p):
        tables, _ = schema(con)
        for t in PEOPLE:
            if t in tables:
                return self.table(con, {**p, "name": t})
        return self.page("People", "<p>This corpus has no people table.</p>", con)

    ROUTES = {"/": "home", "/search": "search", "/item": "item", "/table": "table", "/row": "row",
              "/people": "people"}

    def handle(self, path, query):
        p = {k: v[0] for k, v in parse_qs(query).items()}
        fn = self.ROUTES.get(path)
        if not fn:
            return 404, self.page("Not found", "<p>No such page.</p>")
        con = connect(self.db)
        try:
            return 200, getattr(self, fn)(con, p)
        except (sqlite3.Error, ValueError) as e:
            return 400, self.page("Error", f"<pre>{esc(e)}</pre>")
        finally:
            close(con)


def make_server(db, port=7790, host="127.0.0.1"):
    app = App(db)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlparse(self.path)
            t0 = time.perf_counter()
            code, text = app.handle(u.path, u.query)
            data = text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {code} {self.path} {time.perf_counter() - t0:.3f}s",
                  flush=True)

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default_db = None
    try:
        sys.path[:0] = [str(Path(__file__).resolve().parent)]
        from config import DB_PATH as default_db  # noqa: E402
    except Exception:
        pass
    ap.add_argument("--db", default=default_db, required=default_db is None)
    ap.add_argument("--port", type=int, default=7790)
    a = ap.parse_args(argv)
    if not Path(a.db).exists():
        sys.exit(f"no database at {a.db}")
    srv = make_server(a.db, a.port)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} serving {a.db} read-only on http://127.0.0.1:{a.port}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
