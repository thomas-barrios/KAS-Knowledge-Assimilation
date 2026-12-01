"""One entry for any project's corpus (PLAN step 7, plan 01).

  python kas/kas.py --project <P> init                 folders raw/ media/ lessons/ repo/, empty kas.db, project.json
  python kas/kas.py --project <P> status               items=N described=N embedded=N
  python kas/kas.py --project <P> <cmd> [args...]      runs the existing module for <cmd> on that corpus:
      assimilate -> assimilate.py   describe -> describe_course.py   embed -> embed.py
      query      -> describe_course.py query            browse   -> browse.py
      import     -> importer.py <src> [--kind all|files|mail]  (files + .eml/.mbox, incremental)

The corpus is <corpus-root>\\<P> (default root C:\\KAS-Corpus). Every module runs as a subprocess with KAS_CORPUS,
KAS_DB and INDEX_DB set to that project, so config.py points it at the project's own folder and kas.db; no
module is changed and corpora are never shared. Not built yet: media and the GPU path (plan 03).
"""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

KAS_DIR = Path(__file__).resolve().parent
REPO_ROOT = KAS_DIR.parent
DEFAULT_ROOT = Path(r"C:\KAS-Corpus")
PROJECT_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
FOLDERS = ("raw", "media", "lessons", "repo")
COMMANDS = {
    "assimilate": ["assimilate.py"],
    "describe": ["describe_course.py"],
    "embed": ["embed.py"],
    "query": ["describe_course.py", "query"],
    "browse": ["browse.py"],
    "import": ["importer.py"],
}
# kas.db schema = db.py tables + repo.py migrate (columns, blobs/attachments) + the step-5 tables of common.py,
# built by the code itself in a subprocess pointed at the new path (no schema text copied here)
SCHEMA_PY = (
    "import sys; sys.path.insert(0, sys.argv[1])\n"
    "import db, repo, common\n"
    "con = db.connect()\n"
    "for t, c, typ in repo.MIGRATE:\n"
    "    if c not in {r[1] for r in con.execute(f'PRAGMA table_info({t})')}:\n"
    "        con.execute(f'ALTER TABLE {t} ADD COLUMN {c} {typ}')\n"
    "con.executescript(repo.TABLES)\n"
    "con.commit()\n"
    "con.close()\n"
    "common.connect().close()\n"
)


def corpus(project, root):
    return Path(root) / project


def project_env(c):
    """Environment for a module run on corpus folder c: config.py reads KAS_CORPUS / KAS_DB, db.py INDEX_DB."""
    db = str(c / "kas.db")
    return dict(os.environ, KAS_CORPUS=str(c), KAS_DB=db, INDEX_DB=db, PYTHONIOENCODING="utf-8")


def cmd_init(c, run=subprocess.run):
    for f in FOLDERS:
        (c / f).mkdir(parents=True, exist_ok=True)
    pj = c / "project.json"
    if not pj.exists():
        pj.write_text(json.dumps({"name": c.name, "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                  "describe_prompt": None}, indent=1), encoding="utf-8")
    p = run([sys.executable, "-c", SCHEMA_PY, str(KAS_DIR)], env=project_env(c), cwd=REPO_ROOT)
    if p.returncode:
        print(f"init: schema build failed (exit {p.returncode})", file=sys.stderr)
        return p.returncode
    print(f"init: {c} ready (kas.db, project.json, {', '.join(FOLDERS)})")
    return 0


def counts(db):
    """(items, described, embedded) of a project's kas.db; 0 for a table that doesn't exist yet."""
    if not Path(db).exists():
        return 0, 0, 0
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        def one(sql):
            try:
                return con.execute(sql).fetchone()[0]
            except sqlite3.OperationalError:
                return 0
        return (one("SELECT count(*) FROM items"), one("SELECT count(DISTINCT ref) FROM describe"),
                one("SELECT count(DISTINCT ref) FROM embed WHERE ref NOT LIKE 'facts:%'"))
    finally:
        con.close()


def cmd_status(c):
    i, d, e = counts(c / "kas.db")
    print(f"items={i} described={d} embedded={e}")
    return 0


def cmd_module(c, cmd, args, run=subprocess.run):
    if not (c / "kas.db").exists():
        print(f"{cmd}: no corpus at {c}; run init first", file=sys.stderr)
        return 2
    mod, *pre = COMMANDS[cmd]
    return run([sys.executable, str(KAS_DIR / mod)] + pre + list(args), env=project_env(c), cwd=REPO_ROOT).returncode


def main(argv=None, run=subprocess.run):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="corpus name: letters, digits, _ or -, at most 40")
    ap.add_argument("--corpus-root", default=str(DEFAULT_ROOT), help=f"folder holding the corpora (default {DEFAULT_ROOT})")
    ap.add_argument("cmd", choices=["init", "status"] + sorted(COMMANDS))
    ap.add_argument("args", nargs=argparse.REMAINDER, help="passed on to the module")
    a = ap.parse_args(argv)
    if not PROJECT_RE.fullmatch(a.project):
        ap.error(f"--project {a.project!r}: use only letters, digits, _ or - (1-40 chars)")  # exits 2
    c = corpus(a.project, a.corpus_root)
    if a.cmd == "init":
        return cmd_init(c, run)
    if a.cmd == "status":
        return cmd_status(c)
    return cmd_module(c, a.cmd, a.args, run)


if __name__ == "__main__":
    sys.exit(main())
