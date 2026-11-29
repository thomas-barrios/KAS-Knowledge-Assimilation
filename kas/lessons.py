"""Course lessons -> audio + keyframes -> (transcribe on DCS4) -> register -> lesson.md; plus a CLI search.

  lessons.py media [--slug S] [--module ID]   MP4 -> 16 kHz Opus + keyframes via takeout_audio.encode; manifest.jsonl
  lessons.py gpu-pack DIR                      copy manifest + new audio to a GPU work folder (e.g. \\\\DCS4\\D$\\...)
  lessons.py gpu-unpack DIR                    copy transcripts back from that folder
  lessons.py transcribe-dcs4                   pack -> wait until DCS4 GPU idle -> transcribe.py there -> unpack,
                                               register, md (detached: takes as long as GTM keeps the GPU busy)
  lessons.py md [--slug S] [--module ID]     lessons/<slug>/<module>/<lesson>.md: transcript with frames at timestamps
  lessons.py search "frase" [--k N]            FTS over registered transcripts -> lesson, @mm:ss, link

Transcribe = copied GTM transcribe.py (large-v3, language auto) with --out on the GPU work folder; register = register.py.
Videos are never moved or deleted: takeout_audio.encode() unlinks its input, so it gets a hard link.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import takeout_audio  # noqa: E402
from config import CORPUS_ROOT, DB_PATH, MEDIA, RAW  # noqa: E402

LESSONS = CORPUS_ROOT / "lessons"
MANIFEST = MEDIA / "manifest.jsonl"


def stamp(s):
    s = int(s or 0)
    return f"{s // 60:02d}:{s % 60:02d}"


def lesson_files(slug=None, module=None):
    for p in sorted((RAW / "curseduca").glob("*/*/*/lesson.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        if (slug and m["slug"] != slug) or (module and m["module"]["id"] != module):
            continue
        yield p, m


def manifest():
    rows = {}
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("lesson") and r.get("status") in ("ok", "dup"):
                rows[r["lesson"]["id"]] = r
    return rows


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(8 << 20):
            h.update(b)
    return h.hexdigest()


def cmd_media(a):
    for d in ("tmp", "audio", "frames"):
        (MEDIA / d).mkdir(parents=True, exist_ok=True)
    done = manifest()
    for p, m in lesson_files(a.slug, a.module):
        lid = m["lesson"]["id"]
        if lid in done or not m.get("file"):
            continue
        vid = CORPUS_ROOT / m["file"]
        if not vid.exists():
            print(f"{lid}: video missing ({vid.name}), skipped")
            continue
        sha = sha256(vid)
        tmp = MEDIA / "tmp" / f"{lid}{vid.suffix}"
        tmp.unlink(missing_ok=True)
        os.link(vid, tmp)  # encode() deletes tmp; the video keeps its other link
        row = {"zip": "curseduca", "member": str(p.relative_to(CORPUS_ROOT)), "name": f"{lid} {m['lesson']['title']}.mp4",
               "size": vid.stat().st_size, "sha256": sha, "zip_date": m["fetched_at"][:16].replace("T", " "),
               "company": "learning",
               "lesson": {"id": lid, "title": m["lesson"]["title"], "slug": m["slug"], "module": m["module"],
                          "url": m["url"], "json": str(p)}}
        r = takeout_audio.encode(tmp, sha, row)
        print(f"{lid} {r['status']} {r.get('duration_s') or 0:.0f}s frames={r.get('frames')} {m['lesson']['title']}")


def cmd_gpu_pack(a):
    w = Path(a.dir)
    (w / "audio").mkdir(parents=True, exist_ok=True)
    (w / "transcripts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(MANIFEST, w / "manifest.jsonl")
    n = 0
    for r in manifest().values():
        if r["status"] != "ok" or (MEDIA / "transcripts" / (Path(r["audio"]).stem + ".json")).exists():
            continue
        dst = w / "audio" / r["audio"]
        if not dst.exists():
            shutil.copy2(MEDIA / "audio" / r["audio"], dst)
            n += 1
    print(f"packed {n} audio files + manifest into {w}")


def cmd_gpu_unpack(a):
    src, dst = Path(a.dir) / "transcripts", MEDIA / "transcripts"
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in src.glob("*"):
        if p.suffix in (".json", ".txt") and not (dst / p.name).exists():
            shutil.copy2(p, dst / p.name)
            n += 1
    print(f"unpacked {n} files into {dst}")


DCS4 = "dcs4"                                   # ~/.ssh/config alias (lowercase)
DCS4_SHARE = Path(r"\\DCS4\D$\KAS-Work")       # same folder as D:\KAS-Work on DCS4
DCS4_DIR = r"D:\KAS-Work"
DCS4_PY = r"D:\Projects\data\venv-whisper\Scripts\python.exe"  # GTM's env, used read-only
IDLE_PCT, IDLE_CHECKS, POLL_S = 10, 5, 60      # GPU util <= 10 % on 5 checks 60 s apart = GTM idle


def ssh(cmd, timeout=None):
    import subprocess
    return subprocess.run(["ssh", "-o", "BatchMode=yes", DCS4, cmd], capture_output=True, text=True, timeout=timeout)


def gpu_util():
    r = ssh("nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits", timeout=60)
    try:
        return int(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def cmd_transcribe_dcs4(a):
    import time
    work = DCS4_SHARE / CORPUS_ROOT.name
    cmd_gpu_pack(argparse.Namespace(dir=work))
    code = DCS4_SHARE / "code"
    code.mkdir(parents=True, exist_ok=True)
    for f in ("transcribe.py", "config.py"):
        shutil.copy2(Path(__file__).with_name(f), code / f)
    quiet = 0
    while quiet < IDLE_CHECKS:
        u = gpu_util()
        quiet = quiet + 1 if u is not None and u <= IDLE_PCT else 0
        print(f"{time.strftime('%H:%M:%S')} DCS4 GPU {u}% (idle {quiet}/{IDLE_CHECKS})", flush=True)
        if quiet < IDLE_CHECKS:
            time.sleep(POLL_S)
    remote = rf'{DCS4_PY} {DCS4_DIR}\code\transcribe.py --out {DCS4_DIR}\{CORPUS_ROOT.name}'
    print(f"{time.strftime('%H:%M:%S')} START on DCS4: {remote}", flush=True)
    r = ssh(remote)
    print(r.stdout[-3000:], r.stderr[-2000:], flush=True)
    if r.returncode:
        raise SystemExit(f"transcribe on DCS4 failed (exit {r.returncode})")
    cmd_gpu_unpack(argparse.Namespace(dir=work))
    import register
    register.main()
    cmd_md(argparse.Namespace(slug=None, module=None))


def cmd_md(a):
    rows = manifest()
    n = 0
    for p, m in lesson_files(a.slug, a.module):
        r = rows.get(m["lesson"]["id"])
        if not r:
            continue
        stem = r["sha256"][:16]
        tj = MEDIA / "transcripts" / f"{stem}.json"
        if not tj.exists():
            continue
        doc = json.loads(tj.read_text(encoding="utf-8"))
        utts = doc.get("utterances") or doc["segments"]
        fi = MEDIA / "frames" / stem / "index.json"
        frames = json.loads(fi.read_text(encoding="utf-8"))["frames"] if fi.exists() else []
        out = LESSONS / m["slug"] / str(m["module"]["id"]) / f"{m['lesson']['id']}.md"
        rel = os.path.relpath(MEDIA / "frames" / stem, out.parent).replace("\\", "/")
        lines = [f"# {m['lesson']['title']}", "",
                 f"{m['module']['title']} · `{m['slug']}` · [aula]({m['url']}) · {stamp(doc.get('duration_s'))}"
                 f" · idioma {doc.get('language')} · {doc.get('model')}", ""]
        fq = [f for f in frames if f.get("t") is not None]
        para, para_t = [], None

        def flush():
            if para:
                lines.extend([f"**@{stamp(para_t)}** " + " ".join(para), ""])
                para.clear()
        for u in utts:
            while fq and fq[0]["t"] <= u["start"]:
                flush()
                f = fq.pop(0)
                lines.extend([f"![@{stamp(f['t'])}]({rel}/{f['file']})", ""])
            if para_t is None or not para or u["start"] - para_t >= 60:
                flush()
                para_t = u["start"]
            spk = f"[{u['speaker']}] " if u.get("speaker") and doc.get("speakers") and len(doc["speakers"]) > 1 else ""
            para.append(spk + u["text"])
        flush()
        for f in fq:
            lines.extend([f"![@{stamp(f['t'])}]({rel}/{f['file']})", ""])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines), encoding="utf-8")
        n += 1
    print(f"wrote {n} lesson.md under {LESSONS}")


def fold(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def cmd_search(a):
    con = sqlite3.connect(DB_PATH)
    q = '"' + a.query.replace('"', '""') + '"'
    hits = con.execute("SELECT c.ref, i.extra FROM content c JOIN items i ON c.ref = 'item:' || i.id "
                       "WHERE content MATCH ? AND i.kind = 'transcript' ORDER BY rank LIMIT ?",
                       ("text : " + q, a.k)).fetchall()
    words = fold(a.query).split()
    for ref, extra in hits:
        ex = json.loads(extra or "{}")
        le = ex.get("lesson") or {}
        text = con.execute("SELECT text FROM content WHERE ref = ? LIMIT 1", (ref,)).fetchone()[0]
        for line in text.splitlines():
            if all(w in fold(line) for w in words):
                t = re.match(r"\[(\d+:\d\d)", line)
                print(f"{le.get('title', ref)}  @{t.group(1) if t else '?'}  {le.get('url', '')}\n    {line[:200]}")
                break
        else:
            print(f"{le.get('title', ref)}  (phrase spans lines)  {le.get('url', '')}")
    if not hits:
        print("no hits")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("media", "md"):
        s = sub.add_parser(name)
        s.add_argument("--slug")
        s.add_argument("--module", type=int)
    for name in ("gpu-pack", "gpu-unpack"):
        sub.add_parser(name).add_argument("dir")
    sub.add_parser("transcribe-dcs4")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--k", type=int, default=10)
    a = ap.parse_args()
    {"media": cmd_media, "md": cmd_md, "gpu-pack": cmd_gpu_pack, "gpu-unpack": cmd_gpu_unpack,
     "search": cmd_search, "transcribe-dcs4": cmd_transcribe_dcs4}[a.cmd](a)


if __name__ == "__main__":
    main()
