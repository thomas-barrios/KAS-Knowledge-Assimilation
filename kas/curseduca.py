"""Curseduca fetch: courses page -> lesson tree -> watch + video metadata -> MP4 + lesson.json.

Token file (copied once by the user from the logged-in browser, never committed or logged):
  <SECRETS>\\curseduca.json = {"access_token": "...", "api_key": "..."}
  In the portal's DevTools console:
    copy(JSON.stringify({access_token: localStorage.access_token, api_key: localStorage.api_key,
      cookies: Object.fromEntries(document.cookie.split('; ').map(c => [c.slice(0, c.indexOf('=')), c.slice(c.indexOf('=') + 1)]))}))
  then paste into that file.

  curseduca.py courses                       list what the user's courses page shows -> raw/curseduca/courses.json
  curseduca.py tree <slug>                   module/lesson tree of one course -> raw/curseduca/<slug>/tree.json
  curseduca.py fetch <slug> [--module ID]    per lesson: watch + video metadata, MP4 download, lesson.json

Only courses (and modules) on the user's courses page are taken. One request at a time with pauses.
HTTP 401/403 on the API = session expired: clean stop. Signed/keyed URLs are used once and never stored or logged.
Raw HTML is never saved (the portal inlines the token in it).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import CORPUS_ROOT, MEDIA, RAW, SECRETS  # noqa: E402

PORTAL = "https://portal.imobeduc.com.br"
TENANT = {"tenant_slug": "smartacademy", "tenantId": "1", "tenant_uuid": "4037b710-50c5-11ed-b97b-16058182e383"}
CLAS = "https://clas.curseduca.pro"
PLAYER = "https://player.curseduca.pro"
SHOWCASE = 1  # the tenant's courses page (m/courses)
# Modules not on the courses page but inside an allowed course; user approved 2026-11-29.
EXTRA_MODULES = {"modulos-bonus-mentoria-dza": {500, 503, 504, 505}}
TOKEN_FILE = SECRETS / "curseduca.json"
OUT = RAW / "curseduca"
VIDEOS = MEDIA / "videos"
LOG = CORPUS_ROOT / "curseduca.log"
PAUSE = 1.5          # seconds between API requests
RETRY_409 = 15        # x 60 s
MIN_FREE = 20 << 30  # keep 20 GB free beyond the file being downloaded
URL_KEYS = {"url", "hls", "embed", "file", "headers",  # dropped from saved metadata (signed / keyed / secret)
            "key", "api_key", "apiKey", "token", "access_token", "secret", "signature", "password"}


class SessionExpired(SystemExit):
    pass


class LessonFailed(Exception):
    """One lesson failed (message already redacted); the run goes on with the next lesson."""


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def safe(text):
    """Drop every query string (download links carry the api_key)."""
    return re.sub(r"\?[^\s'\"<>]*", "", str(text))


def session():
    if not TOKEN_FILE.exists():
        raise SystemExit(f"token file missing: {TOKEN_FILE} (see the docstring: copy it from the logged-in browser)")
    tok = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {tok['access_token']}", "api_key": tok["api_key"],
                      "User-Agent": "Mozilla/5.0 (KAS personal offline copy)"})
    for k, v in {**TENANT, "access_token": tok["access_token"], "api_key": tok["api_key"],
                 **tok.get("cookies", {})}.items():
        s.cookies.set(k, v, domain="portal.imobeduc.com.br")
    return s


def get(s, url, kind="json"):
    time.sleep(PAUSE)
    r = s.get(url, timeout=60, allow_redirects=kind == "html")
    if r.status_code in (401, 403) or (kind == "html" and "/login" in r.url):
        raise SessionExpired(f"STOP: {r.status_code} on {safe(url)} - session expired; refresh {TOKEN_FILE}")
    if r.status_code >= 400:
        raise LessonFailed(f"HTTP {r.status_code} on {safe(url)}")
    return r.json() if kind == "json" else r.text


def rsc(html):
    """Concatenated Next.js flight payload (self.__next_f.push([1, "..."]) chunks)."""
    return "".join(json.loads(m) for m in re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', html))


def objects(text, kind):
    """Every {"type": kind, "data": {...}} object in the payload, decoded."""
    dec, out = json.JSONDecoder(), []
    for m in re.finditer(r'\{"type":"%s","data":' % kind, text):
        try:
            out.append(dec.raw_decode(text, m.start())[0])
        except json.JSONDecodeError:
            pass
    return out


def walk(o, kind):
    if isinstance(o, dict):
        if o.get("type") == kind and isinstance(o.get("data"), dict):
            yield o["data"]
        for v in o.values():
            yield from walk(v, kind)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v, kind)


def strip_urls(o):
    if isinstance(o, dict):
        return {k: strip_urls(v) for k, v in o.items() if k not in URL_KEYS}
    if isinstance(o, list):
        return [strip_urls(v) for v in o]
    return o


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# ---------- courses page = allowlist

def cmd_courses(s):
    sc = get(s, f"{CLAS}/showcases/{SHOWCASE}")  # what the courses page renders
    seen, rows = set(), []
    for sec in sc.get("sections", []):
        items = [(m.get("contentSlug"), m.get("id"), m.get("title")) for m in sec.get("modules") or []] + \
                [(c.get("slug"), None, c.get("title")) for c in sec.get("contents") or []]
        for slug, mod, title in items:
            if slug and (slug, mod) not in seen:
                seen.add((slug, mod))
                rows.append({"slug": slug, "module_id": mod, "title": title, "section": sec.get("name")})
    if not rows:
        raise SystemExit("STOP: no courses found on the courses page (layout changed or not logged in)")
    write_json(OUT / "courses.json", {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                      "courses": rows})
    by = {}
    for r in rows:
        by.setdefault(r["slug"], []).append(r["module_id"])
    for slug, mods in by.items():
        print(f"{slug:32} {'whole course' if mods == [None] else f'{len(mods)} modules'}")
    return rows


def allowlist():
    p = OUT / "courses.json"
    if not p.exists():
        raise SystemExit("run `curseduca.py courses` first")
    al = {}
    for r in json.loads(p.read_text(encoding="utf-8"))["courses"]:
        al.setdefault(r["slug"], set()).add(r["module_id"])
    for slug, mods in EXTRA_MODULES.items():
        al.setdefault(slug, set()).update(mods)
    return al


# ---------- course tree

def cmd_tree(s, slug):
    al = allowlist()
    if slug not in al:
        raise SystemExit(f"STOP: {slug} is not on the user's courses page")
    first = next((m for m in al[slug] if m), None)
    html = get(s, f"{PORTAL}/m/lessons/{slug}" + (f"?moduleId={first}" if first else ""), "html")
    text = rsc(html)
    modules, lessons, seen = [], [], set()
    for mo in objects(text, "MODULE"):
        d = mo["data"]
        mod = {"id": d.get("id"), "uuid": d.get("uuid"), "title": d.get("title"), "lessons": []}
        for le in walk(d, "LESSON"):
            if le.get("uuid") in seen:
                continue
            seen.add(le["uuid"])
            row = {"id": le.get("id"), "uuid": le["uuid"], "title": le.get("title"), "videoId": le.get("videoId"),
                   "type": le.get("type"), "status": le.get("status")}
            mod["lessons"].append(row)
            lessons.append(row)
        if mod["lessons"]:  # submodules nest inside modules; their lessons are already under the parent
            modules.append(mod)
    for le in objects(text, "LESSON"):  # lessons outside any module (root level)
        d = le["data"]
        if d.get("uuid") and d["uuid"] not in seen:
            seen.add(d["uuid"])
            row = {"id": d.get("id"), "uuid": d["uuid"], "title": d.get("title"), "videoId": d.get("videoId"),
                   "type": d.get("type"), "status": d.get("status")}
            modules.append({"id": None, "uuid": None, "title": "(root)", "lessons": [row]}) if not modules or \
                modules[-1]["title"] != "(root)" else modules[-1]["lessons"].append(row)
    if not seen:
        raise SystemExit(f"STOP: no lessons parsed for {slug} (page layout changed)")
    allowed = al[slug]
    if None not in allowed:
        modules = [m for m in modules if m["id"] in allowed]
    tree = {"slug": slug, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modules": modules}
    write_json(OUT / slug / "tree.json", tree)
    for m in modules:
        print(f"{m['id']!s:>6}  {len(m['lessons']):>3} lessons  {m['title']}")
    print(f"{sum(len(m['lessons']) for m in modules)} lessons in {len(modules)} modules")
    return tree


# ---------- lessons

def probe_seconds(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def download(s, url, dst, seconds):
    """The platform download is a re-encode (720p), smaller than video.size; checked by Content-Length + duration."""
    free = shutil.disk_usage(dst.parent).free
    if free < MIN_FREE:
        raise SystemExit(f"STOP: low disk ({free >> 30} GB free) for {dst.name}")
    part = dst.with_suffix(dst.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    hdr = {"Range": f"bytes={have}-"} if have else {}
    for attempt in range(RETRY_409):
        r = s.get(url, headers=hdr, stream=True, timeout=(30, 120))
        if r.status_code != 409:  # 409 = platform still preparing the download copy
            break
        r.close()
        log(f"{dst.name}: 409 (download being prepared), retry {attempt + 1}/{RETRY_409} in 60s")
        time.sleep(60)
    with r:
        if r.status_code in (401, 403):
            raise SessionExpired(f"STOP: {r.status_code} on download {safe(url)}")
        if r.status_code >= 400:
            raise LessonFailed(f"HTTP {r.status_code} on download {safe(url)}")
        if have and r.status_code != 206:
            have = 0
        cr = r.headers.get("Content-Range", "")
        size = int(cr.rsplit("/", 1)[1]) if "/" in cr else int(r.headers.get("Content-Length") or 0) + have
        with open(part, "ab" if have else "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    got = part.stat().st_size
    if size and got != size:
        raise LessonFailed(f"{dst.name} size {got} != Content-Length {size}; .part kept for resume")
    dur = probe_seconds(part)
    if dur is None or abs(dur - seconds) > 3:
        raise LessonFailed(f"{dst.name} duration {dur} != expected {seconds}s; .part kept")
    part.replace(dst)
    return got


def lesson(s, slug, mod, le):
    ldir = OUT / slug / str(mod["id"]) / str(le["id"])
    meta_p = ldir / "lesson.json"
    vid = VIDEOS / f"{le['id']}.mp4"
    if meta_p.exists() and (vid.exists() or not le.get("videoId")):
        return "skip"
    watch = get(s, f"{CLAS}/bff/aulas/{le['uuid']}/watch")
    video = None
    if watch.get("videoId"):
        video = get(s, f"{PLAYER}/videos/{watch['videoId']}")
        if video.get("status") != "AVAILABLE":
            log(f"lesson {le['id']}: video status {video.get('status')}, skipped")
            return "unavailable"
        if not vid.exists():
            t0 = time.time()
            vid.parent.mkdir(parents=True, exist_ok=True)
            size = download(s, video["download"]["url"], vid, int(video["duration"]["seconds"]))
            log(f"lesson {le['id']}: {size / 1e6:.0f} MB in {time.time() - t0:.0f}s")
    meta = {"slug": slug, "module": {"id": mod["id"], "title": mod["title"]},
            "lesson": {"id": le["id"], "uuid": le["uuid"], "title": watch.get("title"),
                       "description": watch.get("description"), "section": watch.get("section"),
                       "complementaries": strip_urls(watch.get("complementaries"))},
            "video": strip_urls(video) if video else None,
            "file": str(vid.relative_to(CORPUS_ROOT)) if video else None,
            "url": f"{PORTAL}/m/lessons/{slug}?classId={le['id']}",
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    write_json(meta_p, meta)
    return "done"


def cmd_fetch(s, slug, module=None):
    tp = OUT / slug / "tree.json"
    tree = json.loads(tp.read_text(encoding="utf-8")) if tp.exists() else cmd_tree(s, slug)
    mods = [m for m in tree["modules"] if module is None or m["id"] == module]
    if not mods:
        raise SystemExit(f"STOP: module {module} not in {slug}'s allowed tree")
    n = {}
    for m in mods:
        for le in m["lessons"]:
            try:
                r = lesson(s, slug, m, le)
            except (LessonFailed, requests.RequestException) as e:
                r = "failed"
                log(f"FAILED {slug} {m['id']} {le['id']}: {safe(str(e))}")
            n[r] = n.get(r, 0) + 1
            log(f"{slug} {m['id']} {le['id']} {r}  {le['title']}")
    log(f"fetch {slug} module={module}: {n}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("courses")
    t = sub.add_parser("tree")
    t.add_argument("slug")
    f = sub.add_parser("fetch")
    f.add_argument("slug")
    f.add_argument("--module", type=int)
    a = ap.parse_args()
    s = session()
    if a.cmd == "courses":
        cmd_courses(s)
    elif a.cmd == "tree":
        cmd_tree(s, a.slug)
    else:
        cmd_fetch(s, a.slug, a.module)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as e:  # never let a traceback print a keyed URL
        log(f"STOP: {type(e).__name__}: {safe(e)}")
        raise SystemExit(1)
