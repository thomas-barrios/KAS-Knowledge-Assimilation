"""YouTube Takeout -> mono 16 kHz Opus, part by part (R9 T0-T2).

Requests each Takeout part through Edge (the signed-in profile does the auth),
waits for the zip in Downloads, turns every video into audio with SHA-256 and
duration in manifest.jsonl, keeps non-video files under meta/, deletes the zip.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, threading, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

JOB = "af47b9c8-a905-4d97-b576-28e0461ddf3d"
STAMP = "takeout-20261127T173540Z"
URL = ("https://takeout-download.usercontent.google.com/download/{stamp}-{n:03d}.zip"
       "?j={job}&i={i}&user=207229754621&authuser=1")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
DOWNLOADS = Path(r"C:\Users\Wolf\Downloads")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MEDIA as OUT  # noqa: E402
VIDEO = {".mp4", ".mkv", ".flv", ".mov", ".webm", ".avi", ".3gp", ".wmv", ".m4v", ".mpg"}
INDEX_PART = 36          # part i=36 is the archive_browser.html-only zip (-001)
MIN_FREE_C = 150 << 30   # Supervisor2 2026-11-28 02:47: no new part below 150 GB free on C:
MIN_FREE_D = 40 << 30
NO_START_S = 300         # requested part with no .crdownload/zip after this -> NEEDS_USER
RE_REQUEST_S = 1800
STALL_S = 900

lock = threading.Lock()


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(OUT / "run.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(p, obj):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def manifest_done():
    done = set()
    m = OUT / "manifest.jsonl"
    if m.exists():
        for line in m.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("status") in ("ok", "dup"):
                done.add((r["zip"], r["member"]))
    return done


def append_manifest(row):
    with lock, open(OUT / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def free(path):
    return shutil.disk_usage(path).free


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


claimed = set()  # sha256 values already being encoded in this run

SCENE = 0.12        # keyframe-to-keyframe change that counts as a new screen
FRAME_EVERY_S = 300  # at least one frame per 5 min even on a static screen
MAX_FRAMES = 3000
PTS_RE = re.compile(r"n:\s*(\d+).*?pts_time:([\d.]+)")


def frames(tmp, sha):
    """Keyframes only (fast decode); keep the first, every scene change, and one per 5 min."""
    d = OUT / "frames" / sha[:16]
    if (d / "index.json").exists():
        return {"frames": len(json.loads((d / "index.json").read_text(encoding="utf-8"))["frames"])}
    d.mkdir(parents=True, exist_ok=True)
    sel = (f"select='isnan(prev_selected_t)+gt(scene,{SCENE})"
           f"+gte(t-prev_selected_t,{FRAME_EVERY_S})',showinfo,scale='min(1280,iw)':-2")
    t0 = time.time()
    r = subprocess.run(["ffmpeg", "-v", "info", "-hide_banner", "-y", "-skip_frame", "nokey", "-i", str(tmp),
                        "-an", "-sn", "-vf", sel, "-fps_mode", "vfr", "-frames:v", str(MAX_FRAMES),
                        "-q:v", "5", str(d / "%05d.jpg")], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    times = [float(m.group(2)) for line in r.stderr.splitlines()
             if "Parsed_showinfo" in line and (m := PTS_RE.search(line))]
    files = sorted(p.name for p in d.glob("*.jpg"))
    if r.returncode != 0 or not files:
        for p in d.glob("*.jpg"):
            p.unlink()
        d.rmdir()
        return {"frames": 0, "frames_error": r.stderr.strip()[-300:] if r.returncode else None}
    idx = [{"file": f, "t": times[i] if i < len(times) else None} for i, f in enumerate(files)]
    (d / "index.json").write_text(json.dumps({"sha256": sha, "scene": SCENE, "every_s": FRAME_EVERY_S,
                                              "frames": idx}, ensure_ascii=False), encoding="utf-8")
    return {"frames": len(files), "frames_s": round(time.time() - t0, 1)}


def encode(tmp, sha, row):
    audio = OUT / "audio" / f"{sha[:16]}.opus"
    try:
        row["duration_s"] = probe_duration(tmp)
        with lock:
            dup = sha in claimed or (audio.exists() and audio.stat().st_size > 0)
            claimed.add(sha)
        if dup:
            row["status"] = "dup"
        else:
            part = audio.with_suffix(".opus.part")
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-vn", "-ac", "1",
                                "-ar", "16000", "-c:a", "libopus", "-b:a", "32k",
                                "-application", "voip", "-f", "opus", str(part)],
                               capture_output=True, text=True)
            if r.returncode != 0 or not part.exists() or part.stat().st_size == 0:
                row["status"] = "no-audio" if "does not contain any stream" in r.stderr or \
                    "Output file does not contain" in r.stderr else "ffmpeg-error"
                row["error"] = r.stderr.strip()[-400:]
                part.unlink(missing_ok=True)
            else:
                os.replace(part, audio)
                row["status"] = "ok"
        row["audio"] = audio.name if row["status"] in ("ok", "dup") else None
        if not dup:
            row.update(frames(tmp, sha))
    except Exception as e:  # keep the loop alive; the row records it
        row["status"], row["error"] = "error", repr(e)
    finally:
        tmp.unlink(missing_ok=True)
        append_manifest(row)
    return row


def process_zip(zpath, workers):
    done = manifest_done()
    t0 = time.time()
    stats = {"videos": 0, "meta": 0, "failed": 0}
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile as e:
        log(f"BADZIP {zpath.name}: {e}")
        zpath.rename(zpath.with_suffix(".bad"))
        return False
    pending = threading.BoundedSemaphore(workers + 2)  # caps tmp files on disk
    futures = []
    with zf, ThreadPoolExecutor(workers) as pool:
        for info in zf.infolist():
            if info.is_dir():
                continue
            ext = Path(info.filename).suffix.lower()
            if ext not in VIDEO:
                zf.extract(info, OUT / "meta" / zpath.stem)
                stats["meta"] += 1
                continue
            if (zpath.name, info.filename) in done:
                continue
            pending.acquire()
            tmp = OUT / "tmp" / f"{zpath.stem}-{len(futures)}{ext}"
            h = hashlib.sha256()
            try:
                with zf.open(info) as src, open(tmp, "wb") as dst:
                    while chunk := src.read(8 << 20):
                        h.update(chunk)
                        dst.write(chunk)
            except Exception as e:  # CRC error etc.
                tmp.unlink(missing_ok=True)
                pending.release()
                stats["failed"] += 1
                append_manifest({"zip": zpath.name, "member": info.filename, "size": info.file_size,
                                 "status": "extract-error", "error": repr(e)})
                continue
            row = {"zip": zpath.name, "member": info.filename, "name": Path(info.filename).name,
                   "size": info.file_size, "sha256": h.hexdigest(),
                   "zip_date": "%04d-%02d-%02d %02d:%02d" % info.date_time[:5]}
            fut = pool.submit(encode, tmp, row["sha256"], row)
            fut.add_done_callback(lambda _f: pending.release())
            futures.append(fut)
        for fut in futures:
            r = fut.result()
            stats["videos"] += 1
            if r["status"] not in ("ok", "dup", "no-audio"):
                stats["failed"] += 1
    log(f"ZIP {zpath.name}: {stats['videos']} videos, {stats['meta']} meta, "
        f"{stats['failed']} failed, {time.time() - t0:.0f}s")
    return stats["failed"] == 0


def edge_request(i):
    url = URL.format(stamp=STAMP, n=i + 1, job=JOB, i=i)
    subprocess.Popen([EDGE, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


ZIP_RE = re.compile(rf"{STAMP}-(\d+)-(\d{{3}})(?: \(\d+\))?\.zip")


def part_of(p):
    """Batch 1 (takeout-<stamp>-1-NNN.zip) is part i = NNN - 1. Re-requested parts came back as a new batch
    (-2-001 (1).zip, 2026-11-28 02:08) whose number does not map to i: those return -1 (assign by request order)."""
    m = ZIP_RE.fullmatch(p.name)
    if not m:
        return None
    return int(m.group(2)) - 1 if m.group(1) == "1" else -1


def is_duplicate_zip(z):
    """Edge sometimes downloads a re-requested part twice (-2-001 and -2-001 (1)): same video members."""
    try:
        with zipfile.ZipFile(z) as zf:
            names = {Path(i.filename).name for i in zf.infolist() if Path(i.filename).suffix.lower() in VIDEO}
    except zipfile.BadZipFile:
        return False
    seen = set()
    m = OUT / "manifest.jsonl"
    if m.exists():
        for line in m.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if not r.get("item_id") and r.get("status") in ("ok", "dup", "no-audio"):
                seen.add(r.get("name"))
    return bool(names) and names <= seen


def completed_zips(known):
    return sorted((p for p in DOWNLOADS.glob(f"{STAMP}-*-*.zip")
                   if p.name not in known and part_of(p) is not None), key=lambda p: p.stat().st_mtime)


def crdownloads():
    return list(DOWNLOADS.glob("*.crdownload"))


def real_size(p):
    """NTFS directory sizes lag for files Edge holds open; ask the file itself."""
    try:
        with open(p, "rb") as f:
            return f.seek(0, 2)
    except OSError:
        return 0


def status():
    parts = load_json(OUT / "parts.json", {})
    rows = []
    m = OUT / "manifest.jsonl"
    if m.exists():
        rows = [json.loads(l) for l in m.read_text(encoding="utf-8").splitlines() if l.strip()]
    by = {}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    hours = sum(r.get("duration_s") or 0 for r in rows if r["status"] in ("ok", "dup")) / 3600
    audio_gb = sum(p.stat().st_size for p in (OUT / "audio").glob("*.opus")) / 1e9
    done = sum(1 for v in parts.get("parts", {}).values() if v.get("done"))
    print(f"parts done {done}/{len(parts.get('parts', {}))} requested; zips processed "
          f"{len(parts.get('zips', {}))}")
    print(f"videos {len(rows)} {by}; hours {hours:.1f}; audio {audio_gb:.2f} GB")
    print(f"free C: {free('C:/') / 2**30:.0f} GB, D: {free(OUT.anchor) / 2**30:.0f} GB")


def run(parts, workers, once, inflight_max):
    for d in ("audio", "meta", "tmp", "frames"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    for t in (OUT / "tmp").iterdir():
        t.unlink()
    state_p = OUT / "parts.json"
    state = load_json(state_p, {"parts": {}, "zips": {}})
    log(f"START parts={parts[0]}..{parts[-1]} workers={workers} once={once}")
    last_size, last_change = -1, time.time()
    while True:
        zips = completed_zips(state["zips"])
        if zips:
            z = zips[0]
            s1 = z.stat().st_size
            time.sleep(5)
            if z.stat().st_size != s1:
                continue
            pi = part_of(z)
            if pi < 0 and is_duplicate_zip(z):
                log(f"DUPZIP {z.name}: every video already processed from another zip; deleted, no part assigned")
                state["zips"][z.name] = {"part": None, "size": s1, "duplicate": True}
                save_json(state_p, state)
                z.unlink()
                continue
            if pi >= 0:
                part_key = str(pi)
            else:  # unmapped batch: oldest requested part that has no zip yet
                waiting = [k for k, v in sorted(state["parts"].items(), key=lambda kv: kv[1]["requested"])
                           if not v.get("zip") and not v.get("done")]
                part_key = waiting[0] if waiting else f"x{len(state['zips'])}"
            state["parts"].setdefault(part_key, {"requested": time.time()})["zip"] = z.name
            state["zips"][z.name] = {"part": part_key, "size": s1, "started": time.time()}
            save_json(state_p, state)
            log(f"GOT {z.name} {s1 / 2**30:.1f} GB (part {part_key})")
            # prefetch next part while this one is processed
            if not once:
                request_next(parts, state, state_p, inflight_max)
            ok = process_zip(z, workers)
            state["zips"][z.name]["ok"] = ok
            if ok:
                z.unlink()
                state["zips"][z.name]["deleted"] = time.time()
                if part_key:
                    state["parts"][part_key]["done"] = time.time()
            else:
                log(f"KEEP {z.name}: failures, zip kept for retry")
            save_json(state_p, state)
            continue
        if once:
            log("ONCE: no more zips")
            return
        if all(state["parts"].get(str(i), {}).get("done") for i in parts):
            log("ALL PARTS DONE")
            return
        request_next(parts, state, state_p, inflight_max)
        # health checks
        cr = crdownloads()
        size = sum(real_size(p) for p in cr)
        now = time.time()
        if size != last_size:
            last_size, last_change = size, now
        elif cr and now - last_change > STALL_S:
            log(f"STALL: {len(cr)} .crdownload not growing for {int(now - last_change)}s")
            last_change = now
        for k, v in state["parts"].items():
            if v.get("zip") or v.get("done"):
                continue
            age = now - v["requested"]
            if not cr and age > NO_START_S and not v.get("warned"):
                log(f"NEEDS_USER: part {k} requested {int(age)}s ago, no download started "
                    f"(Edge prompt or Google sign-in check?)")
                v["warned"] = now
                save_json(state_p, state)
            if not cr and age > RE_REQUEST_S:
                log(f"RE-REQUEST part {k}")
                v["requested"], v["warned"] = now, None
                save_json(state_p, state)
                edge_request(int(k))
        time.sleep(30)


def request_next(parts, state, state_p, inflight_max):
    inflight = sum(1 for v in state["parts"].values() if not v.get("done"))
    # Edge can hold more downloads than we asked for (its own retries): count what is really on disk too
    if inflight >= inflight_max or len(crdownloads()) >= inflight_max:
        return
    if free("C:/") < MIN_FREE_C or free(OUT.anchor) < MIN_FREE_D:
        log(f"LOW DISK: C {free('C:/') >> 30} GB, D {free(OUT.anchor) >> 30} GB; not requesting")
        return
    for i in parts:
        if str(i) not in state["parts"]:
            state["parts"][str(i)] = {"requested": time.time()}
            save_json(state_p, state)
            log(f"REQUEST part {i}")
            edge_request(i)
            return


def main():
    global DOWNLOADS, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default="0-35", help="e.g. 0-35 or 0,3,5")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--inflight", type=int, default=3, help="max parts requested and not done")
    ap.add_argument("--once", action="store_true", help="process zips already in Downloads, request nothing")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--downloads", type=Path, default=DOWNLOADS)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    DOWNLOADS, OUT = a.downloads, a.out
    OUT.mkdir(parents=True, exist_ok=True)
    if a.status:
        return status()
    parts = []
    for tok in a.parts.split(","):
        lo, _, hi = tok.partition("-")
        parts += list(range(int(lo), int(hi or lo) + 1))
    parts = [p for p in parts if p != INDEX_PART]
    run(parts, a.workers, a.once, a.inflight)


if __name__ == "__main__":
    sys.exit(main())
