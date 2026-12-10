"""Move a corpus folder and rewrite the absolute paths stored in its kas.db (and media/manifest.jsonl).

  python kas/move_corpus.py --src C:\\KAS-Corpus\\Smart-Leiloes --dst C:\\KAS-Corpus\\ROI-Investimentos\\Smart-Leiloes
      [--old-prefix D:\\KAS-Corpus\\...]   extra stored prefix to rewrite (repeatable)  [--dry-run]

Steps: backup kas.db (sqlite backup API, to <src>\\_backup\\kas-<ts>.db), rename the folder (same volume),
replace every old prefix with dst in every TEXT column (plain and JSON-escaped forms), then check that no
stored path still names an old prefix and that every items.local_path / repo_path exists.
Stop anything that has the kas.db open (browse, gpu_queue) first.
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path


def text_columns(con):
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        for r in con.execute(f'PRAGMA table_info("{t}")'):
            if (r[2] or "").upper() in ("", "TEXT") or "CHAR" in (r[2] or "").upper():
                yield t, r[1]


def forms(prefix):
    p = prefix.rstrip("\\") + "\\"
    return [(p, None), (p.replace("\\", "\\\\"), "json")]


def rewrite_db(db, olds, dst, dry):
    con = sqlite3.connect(db)
    changed = 0
    try:
        for t, col in list(text_columns(con)):
            for old in olds:
                for (o, kind), (n, _) in zip(forms(old), forms(dst)):
                    k = con.execute(f'SELECT count(*) FROM "{t}" WHERE instr("{col}", ?) > 0', (o,)).fetchone()[0]
                    if k:
                        print(f"  {t}.{col}: {k} rows {'(json)' if kind else ''}")
                        changed += k
                        if not dry:
                            con.execute(f'UPDATE "{t}" SET "{col}" = replace("{col}", ?, ?) WHERE instr("{col}", ?) > 0',
                                        (o, n, o))
        if not dry:
            con.commit()
        left = 0
        for t, col in text_columns(con):
            for old in olds:
                for o, _ in forms(old):
                    left += con.execute(f'SELECT count(*) FROM "{t}" WHERE instr("{col}", ?) > 0', (o,)).fetchone()[0]
        return changed, left
    finally:
        con.close()


def missing_paths(db):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        miss = total = 0
        for col in ("local_path", "repo_path"):
            try:
                rows = con.execute(f"SELECT {col} FROM items WHERE {col} LIKE '_:%'").fetchall()
            except sqlite3.OperationalError:
                continue
            for (p,) in rows:
                total += 1
                miss += not os.path.exists(p)
        return miss, total
    finally:
        con.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--old-prefix", action="append", default=[])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    src, dst = Path(a.src), Path(a.dst)
    if not (src / "kas.db").exists() or dst.exists():
        print(f"stop: need {src}\\kas.db and no {dst}", file=sys.stderr)
        return 2
    olds = [str(src)] + a.old_prefix
    if not a.dry_run:
        bdir = src / "_backup"
        bdir.mkdir(exist_ok=True)
        b = bdir / f"kas-{datetime.now():%Y%m%d-%H%M%S}.db"
        s, d = sqlite3.connect(src / "kas.db"), sqlite3.connect(b)
        s.backup(d)
        s.close(); d.close()
        print(f"backup: {b}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.rename(src, dst)
        print(f"moved: {src} -> {dst}")
    db = (src if a.dry_run else dst) / "kas.db"
    changed, left = rewrite_db(db, olds, str(dst), a.dry_run)
    print(f"rewrite: {changed} rows{' (dry run)' if a.dry_run else ''}, {left} still naming an old prefix")
    man = (src if a.dry_run else dst) / "media" / "manifest.jsonl"
    if man.exists() and not a.dry_run:
        txt = man.read_text(encoding="utf-8")
        new = txt
        for old in olds:
            for (o, _), (n, _) in zip(forms(old), forms(str(dst))):
                new = new.replace(o, n)
        if new != txt:
            man.write_text(new, encoding="utf-8")
            print("manifest.jsonl rewritten")
    if a.dry_run:
        return 0
    miss, total = missing_paths(db)
    print(f"check: {total - miss} of {total} stored file paths exist")
    return 0 if left == 0 and miss == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
