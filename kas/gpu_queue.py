"""One GPU queue for DCS4 (PLAN step 5): transcribe -> (diarize) -> (describe, embed), only while GTM leaves it idle.

  python kas/gpu_queue.py --status            transcribed=X of N, pending, lock holder
  python kas/gpu_queue.py --run               loop: next batch -> lock free -> idle gate -> take lock -> batch -> free
  python kas/gpu_queue.py --run --once        one batch, then exit

Rules (gpu-Gaia brief): a DCS4 GPU job starts only when C:\\KAS-Corpus\\learning\\gpu.lock is free and taken
exclusively by this process, and after lessons.gpu_util() <= 10 on 5 checks 60 s apart. A batch is at most
~60 min of audio / 10 lessons, so GTM gets the GPU back within an hour. Modules 362 and 371 belong to label-Lara.
Transcribe batch = lessons.cmd_transcribe_dcs4 path (pack -> transcribe.py --only <stems> on DCS4 -> unpack ->
register.main() -> cmd_md), large-v3, language auto. Stop between batches: create gpu-queue.STOP or C: < 40 GB.
"""
import argparse
import ctypes
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lessons as L  # noqa: E402
from config import CORPUS_ROOT, DB_PATH, MEDIA  # noqa: E402

LANE = "gpu-Gaia"
LOCK = CORPUS_ROOT / "gpu.lock"
LOG = CORPUS_ROOT / "gpu-queue.log"
STOP = CORPUS_ROOT / "gpu-queue.STOP"
SKIP_MODULES = {362, 371}  # label-Lara's
SLUG_ORDER = ["modulos-mentoria-dza", "imersao-turma39-mentoriadza", "imersao-turma38-mentoriadza", "modulos-bonus"]
DIAR_SLUGS = {"imersao-turma38-mentoriadza", "imersao-turma39-mentoriadza"}
BATCH_S, BATCH_N = 3600, 10
MIN_FREE_GB = 40
IDLE_PCT, IDLE_CHECKS, POLL_S = L.IDLE_PCT, L.IDLE_CHECKS, L.POLL_S
DB_RETRY, DB_WAIT = 12, 5


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---- lock -------------------------------------------------------------------------------------------------------

def pid_alive(pid):
    """Windows: OpenProcess + GetExitCodeProcess (os.kill(pid, 0) would terminate it on Windows)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return k32.GetLastError() == 5  # access denied = exists
    try:
        code = ctypes.c_ulong()
        return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def lock_holder(lock=None):
    """dict of the current holder, None if free. A stale lock (dead pid on Note5) is deleted and logged."""
    lock = lock or LOCK
    try:
        d = json.loads(lock.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, OSError):
        d = {}
    if not pid_alive(d.get("pid")):
        log(f"LOCK stale (holder {d.get('lane')} pid {d.get('pid')} dead): deleted")
        lock.unlink(missing_ok=True)
        return None
    return d


def acquire(lock=None):
    lock = lock or LOCK
    if lock_holder(lock):
        return False
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"lane": LANE, "pid": os.getpid(), "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, f)
    return True


def release(lock=None):
    lock = lock or LOCK
    try:
        d = json.loads(lock.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return
    if d.get("lane") == LANE and d.get("pid") == os.getpid():
        lock.unlink(missing_ok=True)


def wait_lock_free(poll=POLL_S):
    said = None
    while (h := lock_holder()) is not None:
        if said != (h.get("lane"), h.get("pid")):
            log(f"WAIT lock held by {h.get('lane')} pid {h.get('pid')}")
            said = (h.get("lane"), h.get("pid"))
        time.sleep(poll)


# ---- idle gate --------------------------------------------------------------------------------------------------

def idle_gate(util=None, checks=IDLE_CHECKS, pct=IDLE_PCT, poll=POLL_S, sleep=time.sleep):
    """Block until util() <= pct on `checks` consecutive polls `poll` s apart. A busy/unknown reading resets."""
    util = util or L.gpu_util
    quiet, busy_logged = 0, False
    while quiet < checks:
        u = util()
        if u is not None and u <= pct:
            quiet += 1
        else:
            if quiet or not busy_logged:
                log(f"GATE DCS4 GPU {u}% busy: waiting (GTM keeps it)")
                busy_logged = True
            quiet = 0
        if quiet < checks:
            sleep(poll)
    log(f"GATE DCS4 GPU idle {checks}/{checks}")
    return True


# ---- work -------------------------------------------------------------------------------------------------------

def ok_rows():
    return [r for r in L.manifest().values() if r.get("status") == "ok"]


def stem(r):
    return Path(r["audio"]).stem


def order_key(r):
    les = r["lesson"]
    s = les["slug"]
    return (SLUG_ORDER.index(s) if s in SLUG_ORDER else len(SLUG_ORDER), s, les["module"]["id"], les["id"])


def pending_transcribe(rows=None, tdir=None, failed=()):
    tdir = tdir or MEDIA / "transcripts"
    rows = ok_rows() if rows is None else rows
    seen, out = set(), []
    for r in sorted(rows, key=order_key):
        st = stem(r)
        if st in seen or st in failed or r["lesson"]["module"]["id"] in SKIP_MODULES:
            continue
        seen.add(st)
        if not (tdir / f"{st}.json").exists():
            out.append(r)
    return out


def pick_batch(todo, max_s=BATCH_S, max_n=BATCH_N):
    """First rows in queue order up to max_n lessons and ~max_s s of audio; always at least one row."""
    batch, tot = [], 0.0
    for r in todo:
        d = float(r.get("duration_s") or 0)
        if batch and (len(batch) >= max_n or tot + d > max_s):
            break
        batch.append(r)
        tot += d
    return batch


def db_retry(fn, *a, **k):
    for i in range(DB_RETRY):
        try:
            return fn(*a, **k)
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) or i == DB_RETRY - 1:
                raise
            log(f"DB locked, retry {i + 1}/{DB_RETRY} in {DB_WAIT}s")
            time.sleep(DB_WAIT)


def run_transcribe(batch):
    work = L.DCS4_SHARE / CORPUS_ROOT.name
    L.cmd_gpu_pack(argparse.Namespace(dir=work))
    code = L.DCS4_SHARE / "code"
    code.mkdir(parents=True, exist_ok=True)
    for f in ("transcribe.py", "config.py"):
        shutil.copy2(Path(L.__file__).with_name(f), code / f)
    stems = [stem(r) for r in batch]
    remote = rf'{L.DCS4_PY} {L.DCS4_DIR}\code\transcribe.py --out {L.DCS4_DIR}\{CORPUS_ROOT.name} --only ' + " ".join(stems)
    mins = sum(float(r.get("duration_s") or 0) for r in batch) / 60
    log(f"GPU START transcribe {len(batch)} lessons {mins:.0f} min audio lock={LANE} pid={os.getpid()}")
    t0 = time.time()
    r = L.ssh(remote)
    tail = (r.stdout or "")[-1500:].strip().splitlines()
    for line in tail[-12:]:
        log(f"  dcs4: {line}")
    log(f"GPU END transcribe exit {r.returncode} in {time.time() - t0:.0f}s")
    L.cmd_gpu_unpack(argparse.Namespace(dir=work))
    got = [s for s in stems if (MEDIA / "transcripts" / f"{s}.json").exists()]
    missing = [s for s in stems if s not in got]
    if missing:
        log(f"FAIL no transcript for {' '.join(missing)}")
    if got:
        import register
        db_retry(register.main)
        for slug, mod in sorted({(x["lesson"]["slug"], x["lesson"]["module"]["id"]) for x in batch
                                 if stem(x) in got}):
            L.cmd_md(argparse.Namespace(slug=slug, module=mod))
    log(f"BATCH transcribe done {len(got)}/{len(stems)}")
    return missing


def registered_stems(db=None):
    db = db or DB_PATH
    if not Path(db).exists():
        return set()
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        return {Path(p).stem for (p,) in con.execute(
            "SELECT path FROM items WHERE kind='transcript' AND path LIKE 'transcripts/%.txt'")}
    finally:
        con.close()


def status(rows=None, tdir=None, db=None):
    tdir = tdir or MEDIA / "transcripts"
    rows = ok_rows() if rows is None else rows
    regd = registered_stems(db)
    n = len(rows)
    t = sum(1 for r in rows if (tdir / f"{stem(r)}.json").exists() and stem(r) in regd)
    diar = [r for r in rows if r["lesson"]["slug"] in DIAR_SLUGS and (tdir / f"{stem(r)}.json").exists()]
    d = sum(1 for r in diar if (tdir / f"{stem(r)}.diar.json").exists())
    return {"transcribed": (t, n), "diarized": (d, len(diar)), "pending": len(pending_transcribe(rows, tdir))}


def disk_free_gb(path="C:\\"):
    return shutil.disk_usage(path).free / 2**30


def run(once=False, idle_exit_min=120):
    failed, empty_since = {}, None
    log(f"RUN start pid={os.getpid()}")
    while True:
        if STOP.exists():
            log("STOP file present: exit")
            return
        if (gb := disk_free_gb()) < MIN_FREE_GB:
            log(f"STOP C: free {gb:.0f} GB < {MIN_FREE_GB} GB")
            return
        batch = pick_batch(pending_transcribe(failed={s for s, n in failed.items() if n >= 2}))
        if not batch:
            empty_since = empty_since or time.time()
            if once or time.time() - empty_since > idle_exit_min * 60:
                log("RUN no work left: exit")
                return
            time.sleep(300)
            continue
        empty_since = None
        wait_lock_free()
        idle_gate()
        if not acquire():
            log("LOCK taken by another lane after the gate: back to waiting")
            continue
        try:
            for s in run_transcribe(batch):
                failed[s] = failed.get(s, 0) + 1
        finally:
            release()
        if once:
            return


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--idle-exit", type=int, default=120, help="minutes with no work before --run exits")
    a = ap.parse_args()
    if a.run:
        return run(a.once, a.idle_exit)
    s = status()
    h = lock_holder()
    print(f"transcribed={s['transcribed'][0]} of {s['transcribed'][1]}")
    print(f"diarized={s['diarized'][0]} of {s['diarized'][1]}")
    print(f"pending_transcribe={s['pending']} (outside {sorted(SKIP_MODULES)})")
    print(f"lock={'free' if not h else h.get('lane') + ' pid ' + str(h.get('pid'))}")


if __name__ == "__main__":
    main()
