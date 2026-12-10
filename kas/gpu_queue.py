"""One GPU queue for DCS4 (PLAN step 5): transcribe -> (diarize) -> (describe, embed), only while GTM leaves it idle.

  python kas/gpu_queue.py --status            transcribed=X of N, pending, lock holder
  python kas/gpu_queue.py --run               loop: next batch -> lock free -> idle gate -> take lock -> batch -> free
  python kas/gpu_queue.py --run --once        one batch, then exit

Rules (gpu-Gaia brief): a DCS4 GPU job starts only when C:\\KAS-Corpus\\ROI-Investimentos\\Smart-Leiloes\\gpu.lock is free and taken
exclusively by this process, and after lessons.gpu_util() <= 10 on 5 checks 60 s apart. A batch is at most
~10 min of estimated GPU time (transcribe <= 13 h audio / 40 lessons, describe <= 24 lessons, diarize by measured
speed), so GTM gets the GPU back within ~10 min. Modules 362 and 371 belong to label-Lara.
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
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lessons as L  # noqa: E402
from config import CORPUS_ROOT, DB_PATH, MEDIA  # noqa: E402

LANE = "gpu-Gaia"
LOCK = CORPUS_ROOT / "gpu.lock"
LOG = CORPUS_ROOT / "gpu-queue.log"
STOP = CORPUS_ROOT / "gpu-queue.STOP"
HOLD = CORPUS_ROOT / "gpu.hold"  # after END.json the queue keeps gpu.lock while this file exists (Ollama 1-slot run)
HOLD_POLL_S, HOLD_LOG_S = 30, 600
SKIP_MODULES = {362, 371}  # label-Lara's
SLUG_ORDER = ["modulos-mentoria-dza", "imersao-turma39-mentoriadza", "imersao-turma38-mentoriadza", "modulos-bonus"]
DIAR_SLUGS = {"imersao-turma38-mentoriadza", "imersao-turma39-mentoriadza"}
# batch cap = ~10 min of estimated GPU wall time (brief, supervisor 12:50): transcribe ~ audio / 80
GPU_S = 600
BATCH_S, BATCH_N = 15 * 3600, 40  # ~900 min audio at the measured 88-104x ~ 9-10 min GPU (supervisor 2026-11-30)
DIAR_X = 20.0  # diarize speed (x real time) until measured; set from the OK lines of each batch
MIN_FREE_GB = 40
IDLE_PCT, IDLE_CHECKS, POLL_S = L.IDLE_PCT, L.IDLE_CHECKS, L.POLL_S
DB_RETRY, DB_WAIT = 12, 5
# GTM no longer uses DCS4's GPU (user via supervisor, 2026-11-30): default = no idle gate, batches back to back.
# Each batch still takes one gpu_util() reading (no wait): None/unreachable = not idle (wait), foreign load > 10%
# falls back to the full 5x60 s gate. --gate restores the GTM gate: short 2x15 s after our own batch, full 5x60 s
# at start and after foreign load / no reading.
GATE = False
YIELD_S, GATE_YIELD_S = 5, 15  # lock stays free this long after each batch so another KAS lane (Vera) can take it
SHORT_CHECKS, SHORT_POLL = 2, 15


def gate_args(short):
    if not short:
        return {"checks": IDLE_CHECKS, "poll": POLL_S}
    return {"checks": SHORT_CHECKS, "poll": SHORT_POLL} if GATE else {"checks": 1, "poll": 0}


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
    if own_hold(d):
        return d  # our hold lock (gpu.hold): never stale, even after our pid exited
    if not pid_alive(d.get("pid")):
        log(f"LOCK stale (holder {d.get('lane')} pid {d.get('pid')} dead): deleted")
        lock.unlink(missing_ok=True)
        return None
    return d


def own_hold(d):
    """Our hold lock: written as hold:true by release() under gpu.hold, or our lock left by a crashed queue (dead pid)
    while gpu.hold exists. Either way not stale, and our next run takes it over. Other lanes' locks never count."""
    if not (isinstance(d, dict) and d.get("lane") == LANE):
        return False
    return d.get("hold") is True or (HOLD.exists() and not pid_alive(d.get("pid")))


def _write_lock(lock, d):
    tmp = lock.with_name(lock.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.replace(tmp, lock)  # atomic: the lock file never disappears in between


def acquire(lock=None):
    lock = lock or LOCK
    h = lock_holder(lock)
    if h and own_hold(h):  # our own hold lock (left by a STOP exit while gpu.hold exists): take it over in place
        _write_lock(lock, {"lane": LANE, "pid": os.getpid(), "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        log(f"LOCK own hold (pid {h.get('pid')}) taken over by pid {os.getpid()}")
        return True
    if h:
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
        if HOLD.exists() and lock == LOCK:  # gpu.hold: the GPU stays KAS's (GTM fires on "no gpu.lock")
            if not d.get("hold"):
                _write_lock(lock, {"lane": LANE, "pid": os.getpid(), "hold": True, "since": time.strftime(
                    "%Y-%m-%dT%H:%M:%S%z"), "reason": f"{HOLD.name}: waiting for Ollama back to 4 slots"})
            return
        lock.unlink(missing_ok=True)


def wait_lock_free(poll=POLL_S):
    said = None
    while (h := lock_holder()) is not None and not own_hold(h):
        if said != (h.get("lane"), h.get("pid")):
            log(f"WAIT lock held by {h.get('lane')} pid {h.get('pid')}")
            said = (h.get("lane"), h.get("pid"))
        time.sleep(poll)


# ---- idle gate --------------------------------------------------------------------------------------------------

def local_gpu_util():
    """nvidia-smi on this host (DCS4 local mode); None if it can't be read."""
    import subprocess
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=60)
        return int(r.stdout.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def idle_gate(util=None, checks=IDLE_CHECKS, pct=IDLE_PCT, poll=POLL_S, sleep=time.sleep, abort_on_busy=False):
    """Block until util() <= pct on `checks` consecutive polls `poll` s apart. A busy/unknown reading resets,
    or with abort_on_busy returns False at once (the caller holds the lock and must give it back)."""
    util = util or (local_gpu_util if LOCAL else L.gpu_util)
    quiet, busy_logged = 0, False
    while quiet < checks:
        try:
            u = util()
        except Exception as e:  # ssh hang past its timeout, DCS4 unreachable: unknown = not idle
            log(f"GATE DCS4 unreachable ({type(e).__name__}): waiting")
            u = None
        if u is not None and u <= pct:
            quiet += 1
        else:
            why = "unreachable (no reading)" if u is None else f"GPU {u}% busy"
            if abort_on_busy:
                log(f"GATE DCS4 {why}: lock released, waiting")
                return False
            if quiet or not busy_logged:
                log(f"GATE DCS4 {why}: waiting")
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


DIAR_PY = r"D:\Projects\data\venv-diar\Scripts\python.exe"  # GTM's env, read-only; HF_TOKEN from DCS4 user env


def pending_diarize(rows=None, tdir=None, failed=()):
    tdir = tdir or MEDIA / "transcripts"
    rows = ok_rows() if rows is None else rows
    return [r for r in sorted(rows, key=order_key) if r["lesson"]["slug"] in DIAR_SLUGS and stem(r) not in failed
            and (tdir / f"{stem(r)}.json").exists() and not (tdir / f"{stem(r)}.diar.json").exists()]


def run_diarize(batch):
    work = L.DCS4_SHARE / CORPUS_ROOT.name
    code = L.DCS4_SHARE / "code"
    code.mkdir(parents=True, exist_ok=True)
    for f in ("diarize.py", "config.py"):
        shutil.copy2(Path(__file__).with_name(f), code / f)
    stems = [stem(r) for r in batch]
    for s, r in zip(stems, batch):  # the DCS4 copy needs the transcript and its audio
        for sub, name in (("transcripts", f"{s}.json"), ("audio", r["audio"])):
            dst = work / sub / name
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(MEDIA / sub / name, dst)
    remote = rf'{DIAR_PY} {L.DCS4_DIR}\code\diarize.py --out {L.DCS4_DIR}\{CORPUS_ROOT.name} --only ' + " ".join(stems)
    mins = sum(float(r.get("duration_s") or 0) for r in batch) / 60
    log(f"GPU START diarize {len(batch)} lessons {mins:.0f} min audio lock={LANE} pid={os.getpid()}")
    t0 = time.time()
    r = L.ssh(remote)
    global DIAR_X
    for line in (r.stdout or "").strip().splitlines()[-12:]:
        log(f"  dcs4: {line}")
    import re
    speeds = [float(x) for x in re.findall(r"\((\d+(?:\.\d+)?)x\) speakers=", r.stdout or "")]
    if speeds:
        DIAR_X = max(1.0, min(speeds))
        log(f"  diarize speed {DIAR_X:.0f}x: next batch <= {DIAR_X * GPU_S / 3600:.1f} h audio")
    if r.returncode:
        log(f"  dcs4 stderr: {(r.stderr or '').strip().splitlines()[-1:]}")
    log(f"GPU END diarize exit {r.returncode} in {time.time() - t0:.0f}s")
    got = []
    for s in stems:  # diarize rewrites .json/.txt in place: copy all three back over the local ones
        if (work / "transcripts" / f"{s}.diar.json").exists():
            for ext in (".json", ".txt", ".diar.json"):
                shutil.copy2(work / "transcripts" / f"{s}{ext}", MEDIA / "transcripts" / f"{s}{ext}")
            got.append(s)
    missing = [s for s in stems if s not in got]
    if missing:
        log(f"FAIL no diarization for {' '.join(missing)}")
    if got:
        import register
        db_retry(register.main)
        for slug, mod in sorted({(x["lesson"]["slug"], x["lesson"]["module"]["id"]) for x in batch if stem(x) in got}):
            L.cmd_md(argparse.Namespace(slug=slug, module=mod))
    log(f"BATCH diarize done {len(got)}/{len(stems)}")
    return missing


# ---- describe + embed (step 4 code by label-Lara, called as CLIs with OLLAMA_HOST on this lane's tunnel) -------

DESCRIBE_MODEL, EMBED_MODEL = "qwen3:14b", "bge-m3"
# On DCS4 itself (KAS home since 2026-11-30): Ollama and nvidia-smi are local, no ssh tunnel.
LOCAL = os.environ.get("KAS_GPU_LOCAL", "1" if os.environ.get("COMPUTERNAME", "").upper() == "DCS4" else "0") == "1"
OLLAMA_PORT = 11434 if LOCAL else 11436
LARA_HANDOFF = Path(__file__).resolve().parents[1] / ".planning" / "handoff" / "label-Lara.md"
DESCRIBE_N, EMBED_N = 10, 200  # 10 lessons: describe all with 14b, then check all with 32b (one swap per batch);
# --gate: 2 (verify 32b ~3.5 min/lesson, Vera) so a batch stays <= ~10 min GPU;
# DESCRIBE_N adapts after each batch from its measured seconds per lesson
CHECK_MODEL = "qwen3:32b"  # user's option b (2026-11-29): 32b checks the 14b facts
_tunnel = None


def step4_done(p=None):
    p = p or LARA_HANDOFF
    try:
        t = p.read_text(encoding="utf-8")
    except OSError:
        return False
    prog = t.split("## Progress", 1)[-1].split("##", 1)[0]
    return "- [x]" in prog and "- [ ]" not in prog


def course_state(rows=None, db=None, tdir=None):
    """Per module of the manifest (outside SKIP_MODULES): ready-to-describe / ready-to-embed and pending counts.
    A module is ready to describe when all its known rows are registered (and, for immersions, diarized),
    ready to embed when also all described, so no text is embedded or labeled before it is final."""
    db, tdir = db or DB_PATH, tdir or MEDIA / "transcripts"
    rows = ok_rows() if rows is None else rows
    regd = registered_stems(db)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        items = {Path(p).stem: f"item:{i}" for i, p in con.execute(
            "SELECT id, path FROM items WHERE kind='transcript' AND dup_of IS NULL AND path LIKE 'transcripts/%.txt'")}
        desc = {r: any(v for v in json.loads(d or "{}").values()) for r, d in con.execute(
            "SELECT ref, dossier FROM describe WHERE model=?", (DESCRIBE_MODEL,))}
        emb = {r for (r,) in con.execute("SELECT DISTINCT ref FROM embed WHERE model=?", (EMBED_MODEL,))}
    except sqlite3.OperationalError:
        desc, emb = {}, set()
    finally:
        con.close()
    mods = {}
    for r in rows:
        m = r["lesson"]["module"]["id"]
        if m in SKIP_MODULES:
            continue
        s = stem(r)
        d = mods.setdefault(m, {"final": True, "undesc": 0, "unemb": 0, "n": 0})
        d["n"] += 1
        diar_ok = r["lesson"]["slug"] not in DIAR_SLUGS or (tdir / f"{s}.diar.json").exists()
        ref = items.get(s)
        if s not in regd or not ref or not diar_ok:
            d["final"] = False
            continue
        if ref not in desc:
            d["undesc"] += 1
        elif ref not in emb or (desc[ref] and f"facts:{ref}" not in emb):
            d["unemb"] += 1
    describe = sorted(m for m, d in mods.items() if d["final"] and d["undesc"])
    embed = sorted(m for m, d in mods.items() if d["final"] and not d["undesc"] and d["unemb"])
    return {"describe": describe, "embed": embed, "mods": mods}


def ensure_tunnel():
    import socket
    import subprocess
    global _tunnel

    def up():
        with socket.socket() as s:
            s.settimeout(2)
            return s.connect_ex(("127.0.0.1", OLLAMA_PORT)) == 0
    if up():
        return True
    if LOCAL:
        log(f"FAIL local Ollama not answering on 127.0.0.1:{OLLAMA_PORT}")
        return False
    _tunnel = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-N", "-L", f"{OLLAMA_PORT}:127.0.0.1:11434", L.DCS4],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    for _ in range(20):
        time.sleep(1)
        if up():
            log(f"TUNNEL ollama 127.0.0.1:{OLLAMA_PORT} -> dcs4 (pid {_tunnel.pid})")
            return True
    log("FAIL ollama tunnel did not come up")
    return False


KEEP_ALIVE = "30m"  # models stay loaded across pauses (embed CLI flag; verify via VF.KEEP_ALIVE in-process).
# describe_course.py has no flag (KEEP_ALIVE="5m" inside, label-Lara's file): a 14b unload there costs ~10 s.
PROBE_S = 30  # an Ollama call through the tunnel must answer /api/ps within this (supervisor 2026-11-30)


def tunnel_ok(timeout=PROBE_S):
    """HTTP probe through the tunnel: a TCP connect succeeds even when the ssh channel is dead (16:00 stall)."""
    import requests
    try:
        return requests.get(f"http://127.0.0.1:{OLLAMA_PORT}/api/ps", timeout=timeout).status_code == 200
    except Exception:
        return False


def heal_tunnel(probe=None, stop=None, ensure=None):
    """Probe the tunnel; on failure close ours and open a new one. True if Ollama answers afterwards."""
    probe, stop, ensure = probe or tunnel_ok, stop or stop_tunnel, ensure or ensure_tunnel
    if probe():
        return True
    log(f"TUNNEL probe failed (no /api/ps answer in {PROBE_S}s): reopening")
    stop()
    ok = ensure() and probe()
    log(f"TUNNEL {'reopened' if ok else 'still dead'}")
    return ok


def tunnel_watchdog(stop_evt, every=60, fails=2, heal=None):
    """While a verify batch runs: probe every `every` s; after `fails` failed probes in a row reopen the tunnel,
    so a hung check breaks at once (its group stays unverified) instead of waiting out the 900 s read timeout."""
    heal, bad = heal or heal_tunnel, 0
    while not stop_evt.wait(every):
        if tunnel_ok():
            bad = 0
            continue
        bad += 1
        if bad >= fails:
            heal()
            bad = 0


def stop_tunnel():
    global _tunnel
    if _tunnel and _tunnel.poll() is None:
        _tunnel.terminate()
        log(f"TUNNEL stopped (pid {_tunnel.pid})")
    _tunnel = None


def run_cli(stage, args, logname):
    import subprocess
    if not ensure_tunnel():
        return 1
    env = dict(os.environ, OLLAMA_HOST=f"http://127.0.0.1:{OLLAMA_PORT}")
    log(f"GPU START {stage} {' '.join(args)} lock={LANE} pid={os.getpid()}")
    t0 = time.time()
    with open(CORPUS_ROOT / logname, "a", encoding="utf-8") as f:
        f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(args)}\n")
        f.flush()
        for i in range(DB_RETRY):
            p = subprocess.run([sys.executable, str(Path(__file__).with_name(args[0]))] + args[1:], env=env,
                               stdout=f, stderr=subprocess.STDOUT, cwd=Path(__file__).resolve().parents[1])
            if p.returncode == 0 or "database is locked" not in (CORPUS_ROOT / logname).read_text(
                    encoding="utf-8", errors="replace")[-3000:]:
                break
            log(f"DB locked in {stage}, retry {i + 1}/{DB_RETRY} in {DB_WAIT}s")
            time.sleep(DB_WAIT)
    tail = (CORPUS_ROOT / logname).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
    log(f"GPU END {stage} exit {p.returncode} in {time.time() - t0:.0f}s: {tail[0][:200] if tail else ''}")
    return p.returncode


def run_describe(mods):
    return run_cli("describe", ["describe_course.py", "--modules", ",".join(map(str, mods)), "--limit",
                                str(DESCRIBE_N), "--parallel", "1", "--no-gpu-wait"], "gpu-describe.log")
    # parallel 1: parallel 2 returned empty fact lists for 11.4 (supervisor, 2026-11-29)


def redo(refs):
    """One-off under lock + gate: re-describe these refs (--redo), drop their facts: embed rows, re-embed them."""
    wait_lock_free()
    while not (acquire() and idle_gate(abort_on_busy=True)):
        release()
        idle_gate(checks=1)
        wait_lock_free()
    try:
        return redo_locked(refs)
    finally:
        release()
        stop_tunnel()


def redo_locked(refs):
    """The redo work; the caller holds gpu.lock and has passed the idle gate."""
    rc = run_cli("describe-redo", ["describe_course.py", "--all", "--refs", ",".join(refs), "--redo", "--parallel",
                                   "1", "--no-gpu-wait"], "gpu-describe.log")
    if rc:
        return rc
    if run_verify(refs=refs, reembed=lambda changed: None) is None:
        return 1
    return reembed_facts(refs)  # its facts changed in the redo either way


def ref_modules(refs, db=None):
    """Module ids of item refs (from items.extra lesson.module.id)."""
    con = sqlite3.connect(f"file:{db or DB_PATH}?mode=ro", uri=True, timeout=30)
    try:
        out = set()
        for r in refs:
            row = con.execute("SELECT extra FROM items WHERE id=?", (int(r.split(":")[1]),)).fetchone()
            m = ((json.loads(row[0] or "{}").get("lesson") or {}).get("module") or {}).get("id") if row else None
            if m is not None:
                out.add(m)
        return sorted(out)
    finally:
        con.close()


def drop_fact_embeds(refs, db=None):
    con = sqlite3.connect(db or DB_PATH, timeout=60)
    try:
        def go():
            n = con.execute("DELETE FROM embed WHERE model=? AND ref IN (%s)" % ",".join("?" * len(refs)),
                            [EMBED_MODEL] + [f"facts:{r}" for r in refs]).rowcount
            con.commit()
            return n
        return db_retry(go)
    finally:
        con.close()


def reembed_facts(refs, db=None, runner=None):
    """Changed facts of these refs -> fresh embed rows. embed.py --refs can't (ref_text is None for facts:
    refs), so drop the stale facts: rows and run embed.py --course on the refs' modules, which rebuilds
    facts:<ref> from describe_course.fact_rows and skips everything already embedded."""
    n = drop_fact_embeds(refs, db)
    mods = ref_modules(refs, db)
    log(f"REEMBED dropped {n} facts: embed rows for {' '.join(refs)}; embed --course --modules {mods}")
    if not mods:
        return 1
    args = ["embed.py", "--course", "--modules", ",".join(map(str, mods)), "--keep-alive", KEEP_ALIVE] + (
        ["--db", str(db)] if db else [])
    return (runner or run_cli)("embed-redo", args, "gpu-embed.log")


def described_refs(mods, db=None):
    """Lesson refs of these modules that have a describe row (DESCRIBE_MODEL)."""
    con = sqlite3.connect(f"file:{db or DB_PATH}?mode=ro", uri=True, timeout=30)
    try:
        desc = {r for (r,) in con.execute("SELECT ref FROM describe WHERE model=?", (DESCRIBE_MODEL,))}
        out = []
        for i, extra in con.execute("SELECT id, extra FROM items WHERE kind='transcript' AND dup_of IS NULL"):
            m = ((json.loads(extra or "{}").get("lesson") or {}).get("module") or {}).get("id")
            if m in mods and f"item:{i}" in desc:
                out.append(f"item:{i}")
        return out
    finally:
        con.close()


# 32b verify context (supervisor 2026-11-30 22:00): at num_ctx 12288 (x OLLAMA_NUM_PARALLEL 4 KV slots) qwen3:32b
# sits 34/66 % CPU/GPU and evals at 2.9 tok/s. Measured worst group: 4471 prompt + 728 output tokens (7 facts,
# 15420 chars, 3.45 chars/token). Groups are capped at VERIFY_CHARS so prompt + output + 25 % fits VERIFY_CTX;
# a call that might not fit fails loudly (its facts stay unverified) instead of being truncated.
# Parity 2026-11-30 22:29 on item:37 + item:1 (21 facts): 6144 -> 21/21 same, 10.7 s/fact, 83 % GPU;
# 4096 -> 21/21 same, 6.0 s/fact, 92 % GPU (100 % needs OLLAMA_NUM_PARALLEL=1, after step 5). Was 19.4 s/fact.
VERIFY_CTX = 4096
VERIFY_CHARS = 6000             # user-prompt chars per call (+~1350 system): fits <= 8 facts with the 25 % margin
VERIFY_PREDICT = 1000           # output cap; ~105 tokens per fact, <= 8 facts; prompt (<= ~2900) + cap < ctx
CHARS_PER_TOKEN = 3.2           # conservative (measured 3.45)
OUT_TOKENS_PER_FACT = 120       # conservative (measured 104)
CTX_STATS = {"calls": 0, "max_total": 0, "load_s": 0.0, "over": 0, "full": 0}


def small_ctx(VF):
    """Cap verify groups at VERIFY_CHARS (VF.check looks VF.groups up at call time; verify_facts.py untouched)."""
    orig = getattr(VF.groups, "__wrapped__", VF.groups)

    def groups(blocks, size=VERIFY_CHARS):
        return orig(blocks, min(size, VERIFY_CHARS))
    groups.__wrapped__ = orig
    VF.groups = groups


def ctx_estimate(system, user, n_facts):
    """Estimated prompt + output tokens of one verify call (conservative)."""
    return (len(system) + len(user)) / CHARS_PER_TOKEN + OUT_TOKENS_PER_FACT * n_facts


def ask_ctx(VF, title, group, model, chat_json=None, fallback=None):
    """VF.ask with num_ctx VERIFY_CTX. A call whose estimate + 25 % exceeds the context is not sent at this ctx,
    and an answer that used the whole context/output cap is discarded; both go to `fallback` (default: the
    unmodified VF.ask, num_ctx 12288: slow, complete, never truncated) and are counted (CTX over / CTX full)."""
    import common
    fallback = fallback or (lambda t, g, m: VF.ask(t, g, m))  # looked up only when needed
    user = f"Aula: {title}\n\n" + "\n".join(b for _, b in group) + "\n\nDevolva o JSON com um item por id."
    est = ctx_estimate(VF.SYSTEM, user, len(group))
    if est * 1.25 > VERIFY_CTX:
        CTX_STATS["over"] += 1
        log(f"CTX over: {len(group)} facts, est {est:.0f} tokens * 1.25 > {VERIFY_CTX}: verify_facts.ask (12288)")
        return fallback(title, group, model)
    out, res = (chat_json or common.chat_json)(model, VF.SYSTEM, user, VF.SCHEMA, num_ctx=VERIFY_CTX, temperature=0,
                                               num_predict=VERIFY_PREDICT, keep_alive=VF.KEEP_ALIVE)
    total = res.get("prompt_eval_count", 0) + res.get("eval_count", 0)
    CTX_STATS["calls"] += 1
    CTX_STATS["max_total"] = max(CTX_STATS["max_total"], total)
    CTX_STATS["load_s"] += res.get("load_duration", 0) / 1e9
    if total >= VERIFY_CTX or res.get("eval_count", 0) >= VERIFY_PREDICT:
        CTX_STATS["full"] += 1
        log(f"CTX full: prompt {res.get('prompt_eval_count')} + out {res.get('eval_count')} >= limits: answer "
            f"discarded, verify_facts.ask (12288)")
        return fallback(title, group, model)
    return out


PASS2_STATS = {"deferred": 0, "lessons": 0, "calls": 0, "answered": 0, "load_s": 0.0, "secs": 0.0}


def two_pass_verify(VF, con, refs, chat_json=None):
    """Pass 1 at VERIFY_CTX: a group that does not fit (CTX over) or fills the context (CTX full) is deferred, not
    sent at 12288 one by one (each one reloaded the 32b twice); its facts stay check=unverified. Pass 2: ONLY the
    facts deferred in pass 1, at 12288 with VF.ask's settings, back to back (one model load). Facts judged at 4096
    are never asked again, and facts left unverified for any other reason get no new call."""
    import common
    deferred = set()  # (lesson title, block without its "### id:" line): ids shift when pass 1 drops facts

    def body(b):
        return b.split("\n", 1)[1] if "\n" in b else b

    def defer(title, group, model):
        deferred.update((title, body(b)) for _, b in group)
        return {"checks": []}

    def chat1(title, group, model):
        return ask_ctx(VF, title, group, CHECK_MODEL, chat_json=chat_json, fallback=defer)
    st = VF.verify_refs(con, refs, model=DESCRIBE_MODEL, parallel=1, chat=chat1)
    if not deferred:
        return st
    titles = {t for t, _ in deferred}
    refs2 = [r for r in refs if VF.lesson(con, r)[0] in titles]
    PASS2_STATS.update(deferred=len(deferred), lessons=len(refs2))
    log(f"VERIFY pass 2: {len(deferred)} deferred facts of {len(refs2)} lessons at 12288")

    def chat2(title, group, model):
        sub = [(fid, b) for fid, b in group if (title, body(b)) in deferred]
        if not sub:
            return {"checks": []}  # not deferred: no call, the fact keeps what pass 1 left
        user = f"Aula: {title}\n\n" + "\n".join(b for _, b in sub) + "\n\nDevolva o JSON com um item por id."
        out, res = (chat_json or common.chat_json)(CHECK_MODEL, VF.SYSTEM, user, VF.SCHEMA, num_ctx=12288,
                                                   temperature=0, num_predict=6000, keep_alive=VF.KEEP_ALIVE)
        PASS2_STATS["calls"] += 1
        PASS2_STATS["load_s"] += (res or {}).get("load_duration", 0) / 1e9
        return out
    t0 = time.time()
    st2 = VF.verify_refs(con, refs2, model=DESCRIBE_MODEL, parallel=1, chat=chat2)
    PASS2_STATS["secs"] = time.time() - t0
    answered = st2["verified"] - st2["unverified"]
    PASS2_STATS["answered"] = answered
    st = dict(st)
    st["dropped"] += st2["dropped"]
    st["kept"] -= st2["dropped"] - st2.get("guarded", 0)
    st["unverified"] -= answered
    st["changed"] = list(st["changed"]) + [r for r in st2["changed"] if r not in st["changed"]]
    log(f"VERIFY pass 2 done in {PASS2_STATS['secs']:.0f}s: calls={PASS2_STATS['calls']} answered={answered} "
        f"dropped={st2['dropped']} load_s={PASS2_STATS['load_s']:.0f}")
    return st


def run_verify(mods=(), db=None, verify=None, reembed=None, refs=None):
    """verify_facts.verify_refs on every described lesson of these modules (it skips facts already
    check=supported, so only this batch's new facts and any left by a crash get checked), check model 32b.
    model= is the describe-row lookup (14b), check_model= the checker (32b); before verify_refs had check_model,
    the check went to 32b through its `chat` hook. Lessons that lost facts are re-embedded."""
    refs = described_refs(mods, db) if refs is None else refs
    if not refs:
        return {"verified": 0, "changed": []}
    watch = verify is None
    if verify is None:
        if not (ensure_tunnel() and heal_tunnel()):
            return None
        os.environ["OLLAMA_HOST"] = f"http://127.0.0.1:{OLLAMA_PORT}"
        import common
        import verify_facts as VF
        common.OLLAMA = os.environ["OLLAMA_HOST"]
        VF.KEEP_ALIVE = KEEP_ALIVE  # module constant read at call time by VF.ask (no edit of verify_facts.py)

        small_ctx(VF)

        def verify(con, refs):
            return two_pass_verify(VF, con, refs)
    log(f"GPU START verify {len(refs)} described lessons of modules {mods} check={CHECK_MODEL} lock={LANE} pid={os.getpid()}")
    t0 = time.time()
    con = sqlite3.connect(db or DB_PATH, timeout=60)
    stop_evt = threading.Event()
    if watch:
        threading.Thread(target=tunnel_watchdog, args=(stop_evt,), daemon=True).start()
    try:
        st = db_retry(lambda: verify(con, refs))
        con.commit()
    finally:
        stop_evt.set()
        con.close()
    log(f"GPU END verify in {time.time() - t0:.0f}s: verified={st['verified']} kept={st.get('kept')} "
        f"dropped={st.get('dropped')} unverified={st.get('unverified')} changed={len(st['changed'])} "
        f"unverified_total={unverified_facts(db)} ctx={VERIFY_CTX} calls={CTX_STATS['calls']} "
        f"max_tokens={CTX_STATS['max_total']} load_s={CTX_STATS['load_s']:.0f} ctx_over={CTX_STATS['over']} "
        f"ctx_full={CTX_STATS['full']} deferred={PASS2_STATS['deferred']} pass2_calls={PASS2_STATS['calls']} "
        f"pass2_s={PASS2_STATS['secs']:.0f} pass2_load_s={PASS2_STATS['load_s']:.0f}")
    CTX_STATS.update(calls=0, max_total=0, load_s=0.0, over=0, full=0)
    PASS2_STATS.update(deferred=0, lessons=0, calls=0, answered=0, load_s=0.0, secs=0.0)
    if st["changed"]:
        (reembed or reembed_facts)(st["changed"])
    return st


def run_embed(mods):
    return run_cli("embed", ["embed.py", "--course", "--modules", ",".join(map(str, mods)), "--limit", str(EMBED_N),
                             "--keep-alive", KEEP_ALIVE], "gpu-embed.log")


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


def unverified_facts(db=None, model=DESCRIBE_MODEL):
    """Facts the 32b check left check=unverified (timeouts, malformed answers), all modules."""
    db = db or DB_PATH
    if not Path(db).exists():
        return 0
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        return con.execute("SELECT count(*) FROM describe d, json_tree(d.dossier) j WHERE d.model=? "
                           "AND j.key='check' AND j.value='unverified'", (model,)).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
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


# ---- end chain (plan 04) ----------------------------------------------------------------------------------------
END = CORPUS_ROOT / "END.json"
END_QUERY = "desocupação"


def all_described_refs(db=None):
    """Every registered (non-dup) transcript with a DESCRIBE_MODEL row, all modules (362/371 included)."""
    con = sqlite3.connect(f"file:{db or DB_PATH}?mode=ro", uri=True, timeout=30)
    try:
        return [f"item:{i}" for (i,) in con.execute(
            "SELECT i.id FROM items i JOIN describe d ON d.ref='item:'||i.id AND d.model=? "
            "WHERE i.kind='transcript' AND i.dup_of IS NULL ORDER BY i.id", (DESCRIBE_MODEL,))]
    finally:
        con.close()


def run_capture(name, args):
    """Run a kas/ CLI with the tunnel's OLLAMA_HOST; its whole output goes to gpu-end-<name>.log (overwritten).
    Retries on 'database is locked'. Returns (exit code, output)."""
    import subprocess
    out = CORPUS_ROOT / f"gpu-end-{name}.log"
    env = dict(os.environ, OLLAMA_HOST=f"http://127.0.0.1:{OLLAMA_PORT}", PYTHONIOENCODING="utf-8")
    for i in range(DB_RETRY):
        p = subprocess.run([sys.executable, str(Path(__file__).with_name(args[0]))] + args[1:], env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=Path(__file__).resolve().parents[1])
        text = (p.stdout or "") + (p.stderr or "")
        if p.returncode == 0 or "database is locked" not in text[-3000:]:
            break
        log(f"DB locked in end {name}, retry {i + 1}/{DB_RETRY} in {DB_WAIT}s")
        time.sleep(DB_WAIT)
    out.write_text(f"# {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(args)}\n# exit {p.returncode}\n{text}",
                   encoding="utf-8")
    return p.returncode, text


def _changed(text):
    """Refs from verify_facts --guard-only's last line 'guarded=G dropped=D changed=a,b|-'."""
    for line in reversed(text.strip().splitlines()):
        if line.startswith("guarded="):
            v = line.split("changed=", 1)[-1].strip()
            return [] if v in ("", "-") else v.split(",")
    return []


def run_end(db=None, capture=None, verify=None, reembed=None, end_path=None):
    """End-of-run chain (gpu-Gaia brief, plan 04). The caller holds gpu.lock. Steps, in order:
    verify every described lesson with the 32b check (facts with no check yet or check=unverified; supported
    ones are skipped by verify_refs) -> verify_facts --guard-only --all -> re-embed the facts the guard changed ->
    check_corpus counts --strict -> check_corpus cite --n 10 -> describe_course query "desocupação" --k 10 --check.
    Each step's output: gpu-end-<step>.log. Writes END.json {started, ended, ok, steps:[{step, exit, secs, ...}],
    status} and returns it. A failing step is recorded and the chain goes on (the supervisor reviews END.json)."""
    if capture is None:
        capture = run_capture
        ensure_tunnel()  # query --check and the re-embeds go through it; verify heals it itself
    end_path = end_path or END
    t_start = time.strftime("%Y-%m-%d %H:%M:%S")
    log(f"END chain start lock={LANE} pid={os.getpid()}")
    steps = []

    def step(name, fn):
        t0 = time.time()
        try:
            rc, extra = fn()
        except Exception as e:  # noqa: BLE001 - recorded in END.json, the chain goes on
            rc, extra = 1, {"error": f"{type(e).__name__}: {e}"[:300]}
        steps.append({"step": name, "exit": rc, "secs": round(time.time() - t0), **extra})
        log(f"END step {name} exit {rc} in {time.time() - t0:.0f}s {json.dumps(extra, ensure_ascii=False)[:300]}")

    def verify_all():
        refs = all_described_refs(db)
        st = run_verify(refs=refs, db=db, verify=verify, reembed=reembed)
        if st is None:
            return 1, {"lessons": len(refs), "error": "tunnel/Ollama not reachable"}
        return 0, {"lessons": len(refs), **{k: st.get(k) for k in ("verified", "kept", "dropped", "unverified")},
                   "changed": len(st.get("changed") or [])}

    guard_changed = []

    def guard_all():
        rc, text = capture("guard", ["verify_facts.py", "--guard-only", "--all"] + (["--db", str(db)] if db else []))
        guard_changed[:] = _changed(text)
        return rc, {"changed": len(guard_changed), "last": text.strip().splitlines()[-1][:200] if text.strip() else ""}

    def reembed_guard():
        if not guard_changed:
            return 0, {"refs": 0}
        return (reembed or reembed_facts)(guard_changed) or 0, {"refs": len(guard_changed)}

    def cli(name, args):
        def go():
            rc, text = capture(name, args)
            lines = text.strip().splitlines()
            return rc, {"log": f"gpu-end-{name}.log", "tail": lines[-5:]}
        return go

    dbarg = ["--db", str(db)] if db else []
    step("verify_all", verify_all)
    step("guard_all", guard_all)
    step("reembed_guard", reembed_guard)
    step("counts_strict", cli("counts", ["check_corpus.py"] + dbarg + ["counts", "--strict"]))
    step("cite_10", cli("cite", ["check_corpus.py"] + dbarg + ["cite", "--n", "10"]))
    step("query_check", cli("query", ["describe_course.py", "query", END_QUERY, "--k", "10", "--check"] + dbarg))
    try:
        s = status(db=db)
        st = {"transcribed": list(s["transcribed"]), "diarized": list(s["diarized"]),
              "unverified_facts": unverified_facts(db)}
    except Exception as e:  # noqa: BLE001
        st = {"error": f"{type(e).__name__}: {e}"[:300]}
    res = {"started": t_start, "ended": time.strftime("%Y-%m-%d %H:%M:%S"), "lane": LANE, "pid": os.getpid(),
           "ok": all(x["exit"] == 0 for x in steps), "steps": steps, "status": st}
    tmp = Path(str(end_path) + ".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, end_path)
    log(f"END chain done ok={res['ok']} -> {end_path}")
    return res


def hold_lock(sleep=time.sleep):
    """After the end chain: keep gpu.lock (caller holds it) while HOLD exists, checked every HOLD_POLL_S, so GTM
    cannot load models before Ollama is back to 4 slots. Logs on entry, every HOLD_LOG_S, and on release."""
    if not HOLD.exists():
        return 0
    t0 = last = time.time()
    log(f"HOLD: waiting for 4-slot restore ({HOLD} exists; gpu.lock kept)")
    while HOLD.exists():
        sleep(HOLD_POLL_S)
        if time.time() - last >= HOLD_LOG_S:
            last = time.time()
            log(f"HOLD: waiting for 4-slot restore ({time.time() - t0:.0f}s)")
    log(f"HOLD released after {time.time() - t0:.0f}s: freeing gpu.lock")
    return time.time() - t0


def end_locked():
    """--end: take the lock (no gate: DCS4's GPU is KAS's alone), run the chain, free the lock."""
    u, e = end_guard()
    if u or e:
        log(f"END held: {u} undescribed, {e} unembedded outside {sorted(SKIP_MODULES)}; --end refused")
        return 2
    wait_lock_free()
    while not acquire():
        wait_lock_free()
    try:
        ok = run_end()["ok"]
        hold_lock()
        return 0 if ok else 1
    finally:
        release()
        stop_tunnel()


def end_ready(stages, done=None):
    """The end chain is due when the queue runs the describe+embed stages, step 4 is done, and END.json isn't
    written yet (the caller has already found no other job)."""
    return {"describe", "embed"} <= set(stages) and (done or step4_done)() and not END.exists()


STAGES = ("transcribe", "diarize", "describe", "embed")


def next_job(failed, stages=STAGES):
    """(stage, payload) in priority order transcribe > diarize > describe > embed, or None. A stem / module
    that failed (or made no progress) twice is left out and named in the log for the human."""
    bad = {k for k, n in failed.items() if n >= 2}
    if "transcribe" in stages and (b := pick_batch(pending_transcribe(
            failed={k[1] for k in bad if k[0] == "transcribe"}))):
        return "transcribe", b
    if "diarize" in stages and (b := pick_batch(pending_diarize(failed={k[1] for k in bad if k[0] == "diarize"}),
                                                max_s=DIAR_X * GPU_S)):
        return "diarize", b
    if {"describe", "embed"} & set(stages) and step4_done():
        cs = course_state()
        if "describe" in stages and (m := [x for x in cs["describe"] if ("describe", x) not in bad]):
            return "describe", m
        if "embed" in stages and (m := [x for x in cs["embed"] if ("embed", x) not in bad]):
            return "embed", m
    return None


def describe_slice(mods, n, db=None):
    """Modules that describe_course --modules <mods> --limit n will actually reach: the first n undescribed
    registered transcripts of mods in item-id order (describe_course.lessons order)."""
    con = sqlite3.connect(f"file:{db or DB_PATH}?mode=ro", uri=True, timeout=30)
    try:
        have = {r for (r,) in con.execute("SELECT ref FROM describe WHERE model=?", (DESCRIBE_MODEL,))}
        out = []
        for i, extra in con.execute("SELECT id, extra FROM items WHERE kind='transcript' AND dup_of IS NULL "
                                    "ORDER BY id"):
            m = ((json.loads(extra or "{}").get("lesson") or {}).get("module") or {}).get("id")
            if m in mods and f"item:{i}" not in have:
                out.append(m)
                if len(out) >= n:
                    break
        return sorted(set(out), key=list(mods).index)
    finally:
        con.close()


def do_job(stage, payload, failed):
    if stage in ("transcribe", "diarize"):
        for s in (run_transcribe if stage == "transcribe" else run_diarize)(payload):
            failed[(stage, s)] = failed.get((stage, s), 0) + 1
        return
    global DESCRIBE_N
    key = "undesc" if stage == "describe" else "unemb"
    if stage == "describe":
        # only the modules the --limit slice reaches go to describe (and get judged); bug 2026-11-30 20:44:
        # all ready modules went in, --limit 10 moved only the first, ~50 others were marked FAIL after 2 batches
        payload = describe_slice(payload, DESCRIBE_N) or payload
    before = {m: d[key] for m, d in course_state()["mods"].items() if m in payload}
    t0 = time.time()
    rc = (run_describe if stage == "describe" else run_embed)(payload)
    after = {m: d[key] for m, d in course_state()["mods"].items() if m in payload}
    if stage == "describe":
        st = run_verify(payload)  # 32b check right after each describe batch, before embed
        if st is None:
            rc = rc or 1
        new = sum(before.values()) - sum(after.values())
        if new > 0:
            per = (time.time() - t0) / new
            if GATE:  # GTM gate: keep each batch within ~10 min of GPU
                DESCRIBE_N = max(1, min(24, int((GPU_S - 60) / per)))
            log(f"  describe+verify {per:.0f}s ({per / 60:.1f} min) per lesson: next describe batch {DESCRIBE_N}")
    # no progress is judged on the whole batch (sum over the slice), never per module
    if rc or sum(after.get(m, 0) for m in payload) >= sum(before.get(m, 0) for m in payload):
        for m in payload:
            failed[(stage, m)] = failed.get((stage, m), 0) + 1
            if failed[(stage, m)] >= 2:
                log(f"FAIL {stage} module {m}: no progress twice, left for the human")


def end_guard(cs=None):
    """(undescribed, unembedded) outside SKIP_MODULES; the end chain may run only when both are 0."""
    cs = cs or course_state()
    return (sum(d["undesc"] for d in cs["mods"].values()), sum(d["unemb"] for d in cs["mods"].values()))


def run(once=False, idle_exit_min=120, stages=STAGES, redo_refs=(), end=True):
    failed, empty_since, short = {}, None, not GATE  # --gate: full gate at queue start
    log(f"RUN start pid={os.getpid()} stages={','.join(stages)}")
    try:
        while True:
            if STOP.exists():
                log("STOP file present: exit")
                return
            if (gb := disk_free_gb()) < MIN_FREE_GB:
                log(f"STOP C: free {gb:.0f} GB < {MIN_FREE_GB} GB")
                return
            job = next_job(failed, stages)
            if not job and end and end_ready(stages):
                u, e = end_guard()
                if u or e:  # the queue is empty only because jobs are stuck: never end on that
                    log(f"END held: {u} undescribed, {e} unembedded outside {sorted(SKIP_MODULES)}; left for the human")
                    return 2
                job = ("end", None)  # nothing left to describe/embed: run the end chain under the lock, then exit
            if not job:
                empty_since = empty_since or time.time()
                if once or time.time() - empty_since >= idle_exit_min * 60:
                    log("RUN no work left: exit")
                    return
                time.sleep(300)
                short = not GATE
                continue
            empty_since = None
            # lock first, then the idle gate under it (taking it after the gate let other lanes take it during
            # the gate, 3 times on 2026-11-29); a busy reading gives the lock back and waits for GTM without it
            wait_lock_free()
            if not acquire():
                continue
            if not idle_gate(abort_on_busy=True, **gate_args(short)):
                release()
                short = False  # foreign load or no reading: next attempt runs the full gate
                idle_gate(checks=1)
                continue
            try:
                job = next_job(failed, stages) or job  # the manifest may have grown during the gate
                if job[0] == "end" and not redo_refs:
                    run_end()
                    hold_lock()  # gpu.hold: keep the lock until Ollama is back to 4 slots
                    return
                if redo_refs and job[0] in ("describe", "embed", "end"):  # transcribe/diarize drained: redo first, once
                    log(f"REDO {' '.join(redo_refs)} exit {redo_locked(list(redo_refs))}")
                    redo_refs = ()
                else:
                    do_job(*job, failed)
            finally:
                release()
            if once:
                return
            short = True  # our own batch just ended
            time.sleep(GATE_YIELD_S if GATE else YIELD_S)
    finally:
        stop_tunnel()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--stages", default=",".join(STAGES), help="comma list of " + ",".join(STAGES))
    ap.add_argument("--redo", help="comma list of refs to re-describe + re-embed once (e.g. item:19); with --run:"
                    " done at the first describe/embed job, i.e. after transcribe/diarize drained")
    ap.add_argument("--idle-exit", type=int, default=120, help="minutes with no work before --run exits")
    ap.add_argument("--end", action="store_true", help="run only the end chain now (under the lock), write END.json")
    ap.add_argument("--no-end", action="store_true", help="--run: exit on no work without the end chain")
    ap.add_argument("--gate", action="store_true", help="GTM idle gate back on (5x60 s; 2x15 s after own batch),"
                    " describe batches sized to ~10 min GPU")
    a = ap.parse_args()
    global GATE, DESCRIBE_N
    if a.gate:
        GATE, DESCRIBE_N = True, 2
    redo_refs = tuple(x for x in (a.redo or "").split(",") if x)
    if a.run:
        return run(a.once, a.idle_exit, tuple(x for x in a.stages.split(",") if x), redo_refs, not a.no_end)
    if a.end:
        return end_locked()
    if redo_refs:
        return redo(list(redo_refs))
    s = status()
    h = lock_holder()
    print(f"transcribed={s['transcribed'][0]} of {s['transcribed'][1]}")
    print(f"diarized={s['diarized'][0]} of {s['diarized'][1]}")
    print(f"pending_transcribe={s['pending']} (outside {sorted(SKIP_MODULES)})")
    cs = course_state()
    n = sum(d["n"] for d in cs["mods"].values())
    print(f"undescribed={sum(d['undesc'] for d in cs['mods'].values())} unembedded="
          f"{sum(d['unemb'] for d in cs['mods'].values())} of {n} lessons outside {sorted(SKIP_MODULES)}"
          f" (step 4 {'done' if step4_done() else 'not done'})")
    print(f"unverified_facts={unverified_facts()} (check=unverified; for the final verify_facts.py --all pass)")
    print(f"lock={'free' if not h else h.get('lane') + ' pid ' + str(h.get('pid'))}")


if __name__ == "__main__":
    sys.exit(main())
