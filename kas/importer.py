"""Import a folder of files or e-mail into the current corpus (PLAN step 7, plan 02). Run through kas.py:

  python kas/kas.py --project <P> import <src> [--kind all|files|mail] [--label L]

files: every file under <src> (read-only) except noise (exe, dll, archives ...). Each is SHA-256 hashed, copied once
       to <corpus>/repo/<sha[:2]>/<sha>.<ext>, registered in items (source_key files:<label>, path = relative path)
       with its text in content (FTS) where it can be read: plain text types as-is, docx/xlsx/pptx via zipfile + xml,
       pdf via pdftotext (optional, on PATH, 60 s timeout; else text null, counted pdf_no_text); audio/video are
       registered as kind media with no text (plan 03 transcribes them).
mail:  .eml files and .mbox mailboxes under <src>; one messages row per mail (mailbox = label) with sender,
       recipients, date, subject; body text in content as msg:<id>; attachments become items (source_key
       mail:<label>, extra.msg = message id) stored once by SHA-256 like files.
Re-run: an input already registered with the same bytes is `same` (untouched); different bytes are `changed`;
only new and changed rows get status 'fetched'. Inputs whose bytes equal an earlier input are counted `dup`
(items.dup_of). Prints: new=N changed=N same=N dup=N pdf_no_text=N attachments=N
"""
import argparse
import email
import email.policy
import hashlib
import json
import mailbox
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

TEXT_EXT = {"txt", "md", "csv", "tsv", "json", "html", "htm", "xml", "log", "rtf", "yaml", "yml"}
OFFICE_EXT = {"docx", "xlsx", "pptx"}
MEDIA_EXT = {"mp4", "mov", "mkv", "avi", "wmv", "webm", "m4v", "mp3", "m4a", "wav", "ogg", "opus", "aac", "flac", "wma"}
NOISE_EXT = {"exe", "dll", "iso", "msi", "zip", "rar", "gz", "7z", "tar", "tmp", "lnk", "db", "sqlite"}
PDF_TIMEOUT = 60


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def connect():
    """The corpus kas.db with the full current schema (same build as kas.py init)."""
    import common
    import db
    import repo
    con = db.connect()
    for t, c, typ in repo.MIGRATE:
        if c not in {r[1] for r in con.execute(f"PRAGMA table_info({t})")}:
            con.execute(f"ALTER TABLE {t} ADD COLUMN {c} {typ}")
    con.executescript(repo.TABLES)
    con.commit()
    con.close()
    return common.connect()


# ---- text -------------------------------------------------------------------------------------------------------

def _xml_text(data, tag):
    root = ET.fromstring(data)
    return [e.text for e in root.iter() if e.tag.endswith("}" + tag) and e.text]


def office_text(path, ext):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if ext == "docx":
            parts = ["word/document.xml"]
            tag = "t"
        elif ext == "pptx":
            parts = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
            tag = "t"
        else:
            parts = [n for n in ("xl/sharedStrings.xml",) if n in names] + sorted(
                n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
            tag = "t"
        out = []
        for n in parts:
            if n in names:
                out += _xml_text(z.read(n), tag)
        return "\n".join(out)


def pdf_text(path):
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    try:
        p = subprocess.run([exe, "-enc", "UTF-8", "-layout", str(path), "-"], capture_output=True, timeout=PDF_TIMEOUT)
    except (subprocess.TimeoutExpired, OSError):
        return None
    t = p.stdout.decode("utf-8", "replace").strip()
    return t if p.returncode == 0 and t else None


def file_text(path, ext):
    """(text or None, kind). kind: text | office | pdf | media | other."""
    try:
        if ext in TEXT_EXT:
            return path.read_bytes().decode("utf-8", "replace"), "text"
        if ext in OFFICE_EXT:
            return office_text(path, ext), "office"
        if ext == "pdf":
            return pdf_text(path), "pdf"
    except (zipfile.BadZipFile, ET.ParseError, KeyError, OSError):
        return None, "other"
    return None, "media" if ext in MEDIA_EXT else "other"


# ---- store ------------------------------------------------------------------------------------------------------

def store_blob(con, data, ext, kind, first_id):
    """Copy bytes once to repo/<sha[:2]>/<sha>.<ext>; returns (sha, repo_path)."""
    h = sha256(data)
    row = con.execute("SELECT repo_path FROM blobs WHERE sha256=?", (h,)).fetchone()
    if row:
        return h, row[0]
    rel = f"{h[:2]}/{h}.{ext}" if ext else f"{h[:2]}/{h}"
    dest = config.REPO / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(dest)
    con.execute("INSERT INTO blobs (sha256, size, repo_path, first_kind, first_id, copied_at) VALUES (?,?,?,?,?,?)",
                (h, len(data), rel, kind, first_id, now()))
    return h, rel


def set_text(con, ref, text, status):
    con.execute("DELETE FROM content WHERE ref=?", (ref,))
    if text:
        con.execute("INSERT INTO content (ref, text, lang, ocr) VALUES (?,?,NULL,0)", (ref, text))
    con.execute("INSERT OR REPLACE INTO extract_log (ref, status, chars, ocr, err, secs, at) VALUES (?,?,?,0,NULL,0,?)",
                (ref, status, len(text or ""), now()))


def upsert_item(con, source_key, rel, name, data, mtime, extra, st, kind_tag):
    """Register one file-like input. Returns 'new' | 'changed' | 'same'; counts dup / pdf_no_text into st."""
    ext = Path(name).suffix.lstrip(".").lower()
    h = sha256(data)
    old = con.execute("SELECT id, sha256 FROM items WHERE source_key=? AND path=?", (source_key, rel)).fetchone()
    # a dup equals an EARLIER item (lower id); a new row is later than every existing one
    first = con.execute("SELECT id FROM items WHERE sha256=? AND id < ? ORDER BY id LIMIT 1",
                        (h, old[0] if old else 1 << 62)).fetchone()
    dup_of = first[0] if first else None
    if dup_of:
        st["dup"] += 1
    if old and old[1] == h:
        return "same"
    if old:
        iid = old[0]
        con.execute("UPDATE items SET size=?, modified=?, sha256=?, dup_of=?, status='fetched', extra=? WHERE id=?",
                    (len(data), mtime, h, dup_of, json.dumps(extra) if extra else None, iid))
    else:
        cur = con.execute(
            "INSERT INTO items (source_key, path, name, ext, size, modified, sha256, dup_of, status, kind, system, "
            "extra, noise_reason) VALUES (?,?,?,?,?,?,?,?,'fetched',?,?,?,'')",
            (source_key, rel, name, ext, len(data), mtime, h, dup_of, kind_tag, source_key.split(":", 1)[0],
             json.dumps(extra) if extra else None))
        iid = cur.lastrowid
    _, rp = store_blob(con, data, ext, kind_tag, iid)
    con.execute("UPDATE items SET repo_path=?, in_repo=1, local_path=? WHERE id=?", (rp, str(config.REPO / rp), iid))
    tmp = config.REPO / rp
    text, kind = file_text(tmp, ext)
    if kind == "media":
        con.execute("UPDATE items SET kind='media' WHERE id=?", (iid,))
    if kind == "pdf" and not text:
        st["pdf_no_text"] += 1
    set_text(con, f"item:{iid}", text, "ok" if text else ("media" if kind == "media" else "no-text"))
    return "changed" if old else "new"


# ---- files ------------------------------------------------------------------------------------------------------

def walk(src, exts=None):
    for p in sorted(Path(src).rglob("*")):
        if p.is_file() and not p.name.endswith(".part"):
            ext = p.suffix.lstrip(".").lower()
            if ext in NOISE_EXT or (exts is not None and ext not in exts):
                continue
            yield p


def import_files(con, src, label, st):
    for p in walk(src, exts=None):
        if p.suffix.lower() in (".eml", ".mbox"):
            continue  # mail goes through --kind mail
        rel = p.relative_to(src).as_posix()
        mtime = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        st[upsert_item(con, f"files:{label}", rel, p.name, p.read_bytes(), mtime, None, st, "file")] += 1
        st["inputs"] += 1


# ---- mail -------------------------------------------------------------------------------------------------------

def _addrs(v):
    return ", ".join(a for _, a in getaddresses([v])) if v else None


def _date(v):
    try:
        return parsedate_to_datetime(v).isoformat()
    except (TypeError, ValueError, IndexError):
        return None


def mail_body(m):
    part = m.get_body(preferencelist=("plain", "html")) if hasattr(m, "get_body") else None
    if part is None:
        return ""
    t = part.get_content()
    if part.get_content_type() == "text/html":
        t = re.sub(r"<[^>]+>", " ", t)
    return t.strip()


def import_message(con, label, key, raw, st):
    m = email.message_from_bytes(raw, policy=email.policy.default)
    mid = (m.get("Message-ID") or "").strip() or f"<sha256:{sha256(raw)}>"
    old = con.execute("SELECT id, message_id FROM messages WHERE mailbox=? AND eml_path=?", (label, key)).fetchone()
    first = con.execute("SELECT id FROM messages WHERE message_id=? AND id < ? ORDER BY id LIMIT 1",
                        (mid, old[0] if old else 1 << 62)).fetchone()
    if first:
        st["dup"] += 1
    st["inputs"] += 1
    if old and old[1] == mid:
        st["same"] += 1
        return
    atts = [p for p in m.iter_attachments()]
    sender = _addrs(m.get("From"))
    row = (mid, label, _date(m.get("Date")), sender, (sender or "").rsplit("@", 1)[-1] or None, _addrs(m.get("To")),
           _addrs(m.get("Cc")), str(m.get("Subject") or ""), 1 if atts else 0, len(raw), key,
           first[0] if first else None)
    if old:
        msg_id = old[0]
        con.execute("UPDATE messages SET message_id=?, mailbox=?, date=?, sender=?, sender_domain=?, to_addrs=?, cc_addrs=?, "
                    "subject=?, has_attachments=?, size=?, eml_path=?, dup_of=?, status='fetched' WHERE id=?", row + (msg_id,))
        st["changed"] += 1
    else:
        msg_id = con.execute("INSERT INTO messages (message_id, mailbox, date, sender, sender_domain, to_addrs, cc_addrs, "
                             "subject, has_attachments, size, eml_path, dup_of, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,"
                             "'fetched')", row).lastrowid
        st["new"] += 1
    head = f"Subject: {row[7]}\nFrom: {sender}\nTo: {row[5]}\nDate: {row[2]}\n\n"
    set_text(con, f"msg:{msg_id}", head + mail_body(m), "ok")
    for a in atts:
        name = a.get_filename() or "attachment.bin"
        data = a.get_payload(decode=True) or b""
        before = st["dup"]
        upsert_item(con, f"mail:{label}", f"{key}/{name}", name, data, row[2], {"msg": msg_id}, st, "attachment")
        st["att_dup"] += st["dup"] - before
        st["dup"] = before  # attachments are not inputs: their dups are counted apart
        con.execute("INSERT OR IGNORE INTO attachments (msg_id, name, sha256, size) VALUES (?,?,?,?)",
                    (msg_id, name, sha256(data), len(data)))
        st["attachments"] += 1


def import_mail(con, src, label, st):
    for p in walk(src, exts={"eml", "mbox"}):
        rel = p.relative_to(src).as_posix()
        if p.suffix.lower() == ".eml":
            import_message(con, label, rel, p.read_bytes(), st)
        else:
            for i, msg in enumerate(mailbox.mbox(str(p), create=False)):
                import_message(con, label, f"{rel}#{i}", msg.as_bytes(), st)


def run(src, kind="all", label=None):
    src = Path(src)
    if not src.is_dir():
        print(f"import: {src} is not a folder", file=sys.stderr)
        return 2, None
    label = label or src.name
    st = dict.fromkeys(("inputs", "new", "changed", "same", "dup", "pdf_no_text", "attachments", "att_dup"), 0)
    con = connect()
    try:
        if kind in ("all", "files"):
            import_files(con, src, label, st)
        if kind in ("all", "mail"):
            import_mail(con, src, label, st)
        con.commit()
    finally:
        con.close()
    print(f"new={st['new']} changed={st['changed']} same={st['same']} dup={st['dup']} pdf_no_text={st['pdf_no_text']} "
          f"attachments={st['attachments']} att_dup={st['att_dup']} inputs={st['inputs']}")
    return 0, st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("--kind", choices=("all", "files", "mail"), default="all", help="all = files and mail (default)")
    ap.add_argument("--label", help="source label (default: the folder name)")
    a = ap.parse_args(argv)
    return run(a.src, a.kind, a.label)[0]


if __name__ == "__main__":
    sys.exit(main())
