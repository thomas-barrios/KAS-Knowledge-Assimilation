"""PLAN step 5 acceptance: corpus reconciliation per slug and a citation spot-check. Read-only.

  python kas/check_corpus.py counts [--strict]          lessons per slug at every stage vs tree.json
  python kas/check_corpus.py cite [--n 10] [--seed 1]   random facts with the transcript lines at +-60 s

Stages (lesson ids, matched against the lessons of each slug's tree.json):
  tree        lessons in raw/curseduca/<slug>/tree.json      video  tree lessons with a videoId
  lesson_json raw/curseduca/<slug>/*/*/lesson.json          mp4    the lesson.json `file` exists
  manifest    media/manifest.jsonl rows ok/dup              transcript  media/transcripts/<audio stem>.json
  registered  items kind=transcript with extra.lesson.id    md     lessons/<slug>/<module>/<id>.md
  described   describe row for that item ref                embedded  embed ref item:<id> or facts:item:<id>
--strict: exit 1 while any stage of any slug is below `video`.
kas.db is opened with a file:...?mode=ro URI; nothing is written anywhere.
"""
import argparse
import json
import random
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import CORPUS_ROOT, DB_PATH  # noqa: E402
from describe_course import CATEGORIES, clean_lines, mmss, secs  # noqa: E402

STAGES = ["tree", "video", "lesson_json", "mp4", "manifest", "transcript", "registered", "md", "described", "embedded"]
WINDOW = 60


def connect_ro(db):
    """Read-only connection: a missing DB fails instead of being created; any write raises."""
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def rows(con, sql, args=()):
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.OperationalError as e:  # table not created yet (e.g. no embed table)
        if "no such table" in str(e):
            return []
        raise


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def trees(root):
    """{slug: (all lesson ids, lesson ids with a videoId)}"""
    out = {}
    for p in sorted((root / "raw" / "curseduca").glob("*/tree.json")):
        t = read_json(p)
        ls = [le for m in t.get("modules") or [] for le in m.get("lessons") or []]
        out[t.get("slug") or p.parent.name] = ({le["id"] for le in ls}, {le["id"] for le in ls if le.get("videoId")})
    return out


def stage_ids(root, con):
    """{stage: set of lesson ids} for the stages after video (global; lesson ids are unique on the platform)."""
    s = {k: set() for k in STAGES[2:]}
    for p in (root / "raw" / "curseduca").glob("*/*/*/lesson.json"):
        m = read_json(p)
        lid = (m.get("lesson") or {}).get("id")
        if lid is None:
            continue
        s["lesson_json"].add(lid)
        if m.get("file") and (root / m["file"]).exists():
            s["mp4"].add(lid)
    man = root / "media" / "manifest.jsonl"
    twins = {}  # audio stem -> lesson ids sharing that video (status dup: one transcript serves all of them)
    for line in (man.read_text(encoding="utf-8").splitlines() if man.exists() else []):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        lid = (r.get("lesson") or {}).get("id")
        if lid is None or r.get("status") not in ("ok", "dup"):
            continue
        s["manifest"].add(lid)
        stem = Path(r["audio"]).stem if r.get("audio") else (r.get("sha256") or "")[:16]
        twins.setdefault(stem, set()).add(lid)
        if stem and (root / "media" / "transcripts" / f"{stem}.json").exists():
            s["transcript"].add(lid)
    for p in (root / "lessons").glob("*/*/*.md"):
        if p.stem.isdigit():
            s["md"].add(int(p.stem))
    refs = {}  # lesson id -> item refs
    for r in rows(con, "SELECT id, extra FROM items WHERE kind='transcript'"):
        lid = ((json.loads(r["extra"] or "{}").get("lesson")) or {}).get("id")
        if lid is not None:
            refs.setdefault(lid, set()).add(f"item:{r['id']}")
    s["registered"] = set(refs)
    described = {r[0] for r in rows(con, "SELECT ref FROM describe")}
    embedded = {r[0] for r in rows(con, "SELECT DISTINCT ref FROM embed")}
    for lid, rs in refs.items():
        if rs & described:
            s["described"].add(lid)
        if any(x in embedded or f"facts:{x}" in embedded for x in rs):
            s["embedded"].add(lid)
    for ids in twins.values():  # a duplicate video (manifest status dup) is registered/described/embedded once, under its twin
        for st in ("registered", "described", "embedded"):
            if ids & s[st]:
                s[st] |= ids
    return s


def counts(root, con):
    """[(slug, {stage: n})] plus a TOTAL row last."""
    ids = stage_ids(root, con)
    table, total = [], {k: 0 for k in STAGES}
    for slug, (all_ids, video) in trees(root).items():
        row = {"tree": len(all_ids), "video": len(video)}
        row.update({k: len(v & all_ids) for k, v in ids.items()})
        table.append((slug, row))
        for k in STAGES:
            total[k] += row[k]
    table.append(("TOTAL", total))
    return table


def short(table):
    """[(slug, stage, n, video)] for every stage below video."""
    return [(slug, k, row[k], row["video"]) for slug, row in table if slug != "TOTAL"
            for k in STAGES[2:] if row[k] < row["video"]]


def cmd_counts(a):
    con = connect_ro(a.db)
    try:
        table = counts(Path(a.corpus), con)
    finally:
        con.close()
    w = max(len(s) for s, _ in table)
    print("slug".ljust(w) + " " + " ".join(STAGES))
    for slug, row in table:
        print(slug.ljust(w) + " " + " ".join(str(row[k]).rjust(len(k)) for k in STAGES))
    gaps = short(table)
    print(f"short={len(gaps)}")
    if a.strict and gaps:
        for slug, k, n, v in gaps:
            print(f"SHORT {slug} {k} {n} < video {v}")
        return 1
    return 0


def facts(con):
    """[(ref, title, category, fact)] from describe.dossier in a stable order (ref, category order, position)."""
    out = []
    for r in sorted(rows(con, "SELECT ref, dossier FROM describe"), key=lambda r: r["ref"]):
        d = json.loads(r["dossier"] or "{}")
        for c in CATEGORIES + sorted(set(d) - set(CATEGORIES)):
            for f in d.get(c) or []:
                if isinstance(f, dict) and f.get("text"):
                    out.append((r["ref"], f.get("lesson") or r["ref"], c, f))
    return out


def transcript(con, ref):
    iid = ref.removeprefix("item:")
    if not iid.isdigit():
        return ""
    r = rows(con, "SELECT text FROM content WHERE content MATCH ? LIMIT 1", (f'ref : "item {int(iid)}"',))
    return r[0][0] if r else ""


def window(text, t, w=WINDOW):
    """Transcript lines whose stamp is within +-w seconds of t."""
    return [line for s, line in clean_lines(text) if abs(s - t) <= w]


def cite(con, n, seed):
    """[(ref, title, category, fact, lines)] for n facts drawn with random.Random(seed)."""
    fs = facts(con)
    pick = random.Random(seed).sample(fs, min(n, len(fs)))
    cache, out = {}, []
    for ref, title, c, f in pick:
        if ref not in cache:
            cache[ref] = transcript(con, ref)
        t = secs(f.get("t"))
        out.append((ref, title, c, f, window(cache[ref], t) if t is not None else []))
    return out, len(fs)


def cmd_cite(a):
    con = connect_ro(a.db)
    try:
        picked, total = cite(con, a.n, a.seed)
    finally:
        con.close()
    for i, (ref, title, c, f, lines) in enumerate(picked, 1):
        print(f"[{i}/{len(picked)}] {title} @{f.get('t')} [{c}] {ref}")
        print(f"  FACT: {f['text']}")
        for line in lines:
            print(f"  | {line}")
        if not lines:
            print(f"  | NO TRANSCRIPT LINES within +-{WINDOW}s")
    print(f"cited={len(picked)} of {total} facts, seed {a.seed}")
    return 0 if picked else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default=str(CORPUS_ROOT))
    ap.add_argument("--db", default=str(DB_PATH))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("counts")
    s.add_argument("--strict", action="store_true")
    s = sub.add_parser("cite")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    return {"counts": cmd_counts, "cite": cmd_cite}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
