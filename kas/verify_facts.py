"""S4-01 option B: a second model pass over labeled course facts; facts their transcript doesn't support are dropped.

For each lesson, the model (qwen3:14b on DCS4, temperature 0) reads every fact with its verbatim quote and the
transcript lines within +-60 s of t, and answers supported | contradicted | not_stated | partial per fact.
Only `supported` is kept (gets "check": "supported" in describe.dossier); the others are removed from the dossier
and written to verify-dropped.jsonl. A fact the model doesn't return, or a malformed answer, is kept with
"check": "unverified" and logged (never a silent drop). Facts with "check": "supported" are skipped unless --redo.

  python kas/verify_facts.py --modules 362,371          # lock + idle gate + tunnel, verify, re-embed changed facts
  python kas/verify_facts.py --modules 362 --counts     # per-lesson fact counts, no model
  python kas/verify_facts.py --refs item:22 --redo
  python kas/verify_facts.py --guard-only --modules 362,371   # negation guard only (no GPU, no Ollama)
  python kas/verify_facts.py --embed-refs item:22,item:31      # re-embed changed facts (lock + gate + tunnel)

Library: verify_refs(con, refs, model, parallel) -> stats; the caller holds gpu.lock and has OLLAMA_HOST set
(gpu-Gaia calls it after each describe batch, before embed).
"""
import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import describe_course as D  # noqa: E402
from config import CORPUS_ROOT  # noqa: E402

LANE = "verify-Vera"
MODEL = D.MODEL
MODULES = D.MODULES
WINDOW = 60
MAX_INPUT = D.MAX_INPUT
KEEP_ALIVE = "5m"
VERDICTS = ["supported", "contradicted", "not_stated", "partial"]
LOCK = CORPUS_ROOT / "gpu.lock"
DROPPED = CORPUS_ROOT / "verify-dropped.jsonl"
LOG = CORPUS_ROOT / "verify-run.log"
PORT = 11438
DB_RETRY, DB_WAIT = 12, 5

SYSTEM = (
    "Você é um revisor rigoroso de um catálogo de fatos extraídos de aulas sobre leilões de imóveis. "
    "Responda apenas com o JSON pedido, em português do Brasil.\n"
    "Para cada fato você recebe: id, o texto do fato, o trecho literal (quote) e as linhas da transcrição "
    "perto do momento citado. Decida se a transcrição diz o que o fato afirma:\n"
    "- supported: a transcrição afirma isso diretamente, com o mesmo sentido.\n"
    "- contradicted: a transcrição diz o contrário ou outra coisa incompatível.\n"
    "- not_stated: a transcrição não diz isso; o fato é uma dedução, um conselho genérico ou uma inversão.\n"
    "- partial: parte do fato está na transcrição, mas o fato acrescenta, generaliza ou exagera algo.\n"
    "Seja estrito: 'supported' só se a transcrição diz o que o fato afirma, com a mesma ação e o mesmo sentido. "
    "Leia a frase inteira do quote, incluindo negações. Um fato que transforma uma frase em outra instrução não é "
    "'supported': 'não deixe de X porque Y' quer dizer que Y não é motivo para desistir de X; não quer dizer "
    "'verifique Y antes de X' (isso é not_stated). Do mesmo modo 'não precisa de Z' não apoia 'confira Z'.\n"
    "Primeiro escreva em transcricao_diz o que a transcrição diz sobre o assunto do fato (paráfrase fiel, com as "
    "negações); depois compare com o fato e dê o verdict.\n"
    "reason: uma frase curta explicando a decisão.\n"
    "Devolva um item por fato, com o mesmo id."
)

SCHEMA = {
    "type": "object",
    "properties": {"checks": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"}, "transcricao_diz": {"type": "string"}, "verdict": {"type": "string", "enum": VERDICTS},
                       "reason": {"type": "string"}},
        "required": ["id", "transcricao_diz", "verdict", "reason"]}}},
    "required": ["checks"],
}


def log(msg, path=None):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    try:
        with open(path or LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def db_retry(fn, *a, **k):
    for i in range(DB_RETRY):
        try:
            return fn(*a, **k)
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) or i == DB_RETRY - 1:
                raise
            time.sleep(DB_WAIT)


# ---- data -------------------------------------------------------------------------------------------------------

def lesson(con, ref):
    """(title, transcript text) of a transcript item ref."""
    r = con.execute("SELECT extra FROM items WHERE id=?", (common.parse_ref(ref)[1],)).fetchone()
    title = ((json.loads(r[0] or "{}").get("lesson") or {}).get("title") if r else None) or ref
    t = con.execute("SELECT text FROM content WHERE ref=? LIMIT 1", (ref,)).fetchone()
    return title, (t[0] if t else "") or ""


def dossier(con, ref, model=MODEL):
    r = con.execute("SELECT dossier FROM describe WHERE ref=? AND model=?", (ref, model)).fetchone()
    return json.loads(r[0] or "{}") if r else None


def key(c, f):
    return (c, f.get("text"), f.get("t"), f.get("quote"))


def window(lines, t, w=WINDOW):
    s = D.secs(t)
    if s is None:
        return ""
    return "\n".join(l for x, l in lines if abs(x - s) <= w)


def block(fid, f, win):
    return (f"### id: {fid}\nfato: {f.get('text')}\nquote: \"{f.get('quote')}\"\nt: {f.get('t')}\n"
            f"transcrição (±{WINDOW} s):\n{win or '(nenhuma linha)'}\n")


def groups(blocks, size=MAX_INPUT):
    """Split [(fid, text)] into calls of at most `size` characters (one block never split)."""
    out, cur, n = [], [], 0
    for fid, b in blocks:
        if cur and n + len(b) > size:
            out.append(cur)
            cur, n = [], 0
        cur.append((fid, b))
        n += len(b)
    if cur:
        out.append(cur)
    return out


# ---- model ------------------------------------------------------------------------------------------------------

def ask(title, group, model):
    user = f"Aula: {title}\n\n" + "\n".join(b for _, b in group) + "\n\nDevolva o JSON com um item por id."
    out, _ = common.chat_json(model, SYSTEM, user, SCHEMA, num_ctx=12288, temperature=0, num_predict=6000,
                              keep_alive=KEEP_ALIVE)
    return out


def parse(out, ids):
    """{id: (verdict, reason)} for well-formed items with a known id and verdict; the rest stays unanswered."""
    res = {}
    if not isinstance(out, dict) or not isinstance(out.get("checks"), list):
        return res
    for it in out["checks"]:
        if not isinstance(it, dict):
            continue
        fid, v = str(it.get("id", "")).strip(), it.get("verdict")
        if fid in ids and v in VERDICTS and fid not in res:
            res[fid] = (v, str(it.get("reason") or "").strip())
    return res


def prepare(con, ref, model=MODEL, redo=False):
    """(title, todo [(fid, category, fact)], blocks [(fid, prompt text)]) of one lesson; DB reads only."""
    d = dossier(con, ref, model)
    if not d:
        return ref, [], []
    title, text = lesson(con, ref)
    lines = D.clean_lines(text)
    todo, i = [], 0
    for c in D.CATEGORIES:
        for f in d.get(c) or []:
            if redo or f.get("check") != "supported":
                todo.append((f"F{i}", c, f))
            i += 1
    return title, todo, [(fid, block(fid, f, window(lines, f.get("t")))) for fid, _, f in todo]


def check(title, blocks, model, chat=None):
    """Model verdicts {fid: (verdict, reason)} and the errors of malformed calls (those facts stay unanswered)."""
    verdicts, errors = {}, []
    for g in groups(blocks):
        try:
            verdicts.update(parse((chat or ask)(title, g, model), {fid for fid, _ in g}))
        except Exception as e:  # malformed JSON, HTTP error: keep these facts unverified
            errors.append(f"{type(e).__name__}: {e}"[:300])
    return verdicts, errors


def apply(con, ref, todo, verdicts, model=MODEL, dropped_path=None, check_model=None):
    """Write the result into describe.dossier (re-read inside a short transaction) and the dropped file."""
    want = {key(c, f): (fid, c, f) for fid, c, f in todo}
    stats = {"verified": len(todo), "kept": 0, "dropped": 0, "unverified": 0}
    drops = []

    def tx():
        stats.update(kept=0, dropped=0, unverified=0)
        drops.clear()
        con.execute("BEGIN IMMEDIATE")
        try:
            d = dossier(con, ref, model) or {}
            new = {}
            for c in D.CATEGORIES:
                new[c] = []
                for f in d.get(c) or []:
                    hit = want.get(key(c, f))
                    if not hit:
                        new[c].append(f)  # not in this pass (already supported, or added meanwhile)
                        continue
                    v = verdicts.get(hit[0])
                    if v is None:
                        new[c].append({**f, "check": "unverified"})
                        stats["kept"] += 1
                        stats["unverified"] += 1
                    elif v[0] == "supported":
                        new[c].append({**f, "check": "supported"})
                        stats["kept"] += 1
                    else:
                        stats["dropped"] += 1
                        drops.append({"ref": ref, "category": c, "fact": f, "verdict": v[0], "reason": v[1],
                                      "model": check_model or model, "at": common.now()})
            for c in d:
                if c not in new:
                    new[c] = d[c]
            con.execute("UPDATE describe SET dossier=? WHERE ref=? AND model=?",
                        (json.dumps(new, ensure_ascii=False), ref, model))
            con.commit()
        except Exception:
            con.rollback()
            raise

    db_retry(tx)
    if drops:
        with open(dropped_path or DROPPED, "a", encoding="utf-8") as fh:
            for x in drops:
                fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    return stats


NEGATIONS = {"nao", "nunca", "jamais", "nem"}  # accent- and case-folded (D.fold)


def negation_guard(f):
    """Reason string if the quote has a negation word and the fact text has none (an inverted claim), else None."""
    q = NEGATIONS & set(D.fold(f.get("quote")).split())
    if q and not NEGATIONS & set(D.fold(f.get("text")).split()):
        return f"quote has negation ({', '.join(sorted(q))}), fact text has none"
    return None


def guard_refs(con, refs, model=MODEL, dropped_path=None, log_path=None):
    """Deterministic pass, no model: drop every fact of these refs that negation_guard flags (whatever its check).
    Returns {"guarded": facts looked at, "dropped", "changed": [refs]}."""
    tot = {"guarded": 0, "dropped": 0, "changed": []}
    for ref in refs:
        d = dossier(con, ref, model)
        if not d:
            continue
        todo, verdicts, i = [], {}, 0
        for c in D.CATEGORIES:
            for f in d.get(c) or []:
                tot["guarded"] += 1
                why = negation_guard(f)
                if why:
                    todo.append((f"G{i}", c, f))
                    verdicts[f"G{i}"] = ("negation_guard", why)
                i += 1
        if not todo:
            continue
        s = apply(con, ref, todo, verdicts, model, dropped_path, "negation_guard")
        log(f"GUARD {ref} dropped={s['dropped']}: " + "; ".join(f"@{f.get('t')} {f.get('text')}" for _, _, f in todo),
            log_path)
        tot["dropped"] += s["dropped"]
        if s["dropped"]:
            tot["changed"].append(ref)
    return tot


def verify_refs(con, refs, model=MODEL, parallel=1, redo=False, chat=None, dropped_path=None, log_path=None,
                check_model=None):
    """Verify the facts of these lesson refs. The caller holds gpu.lock (DCS4 idle) and has OLLAMA_HOST set.
    model = the describe rows' model (qwen3:14b); check_model = the checking model (default: model).
    The negation guard runs first on every fact of the refs (dropped as verdict negation_guard, no model call).
    Returns {"verified", "kept", "dropped" (guard + model), "unverified", "guarded", "changed": [refs whose facts shrank]}."""
    refs = list(refs)
    g = guard_refs(con, refs, model, dropped_path, log_path)  # before the model: guarded facts never reach it
    tot = {"verified": 0, "kept": 0, "dropped": g["dropped"], "unverified": 0, "changed": list(g["changed"]),
           "guarded": g["dropped"]}
    jobs = [(ref, *prepare(con, ref, model, redo)) for ref in refs]  # DB reads stay on the caller's thread
    jobs = [j for j in jobs if j[2]]
    with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
        futs = [(ref, todo, ex.submit(check, title, blocks, check_model or model, chat)) for ref, title, todo, blocks in jobs]
        for ref, todo, fut in futs:
            verdicts, errors = fut.result()
            for e in errors:
                log(f"MALFORMED {ref}: {e} (facts kept unverified)", log_path)
            missing = [fid for fid, _, _ in todo if fid not in verdicts]
            if missing:
                log(f"UNVERIFIED {ref}: no verdict for {','.join(missing)} (kept, check=unverified)", log_path)
            s = apply(con, ref, todo, verdicts, model, dropped_path, check_model)
            log(f"{ref} verified={s['verified']} kept={s['kept']} dropped={s['dropped']} unverified={s['unverified']}",
                log_path)
            for k in ("verified", "kept", "dropped", "unverified"):
                tot[k] += s[k]
            if s["dropped"] and ref not in tot["changed"]:
                tot["changed"].append(ref)
    return tot


def counts(con, modules, model=MODEL):
    out = []
    for ref, title, mod, _ in D.lessons(con, modules):
        d = dossier(con, ref, model)
        facts = [f for c in D.CATEGORIES for f in (d or {}).get(c) or []]
        by = {}
        for f in facts:
            by[f.get("check", "none")] = by.get(f.get("check", "none"), 0) + 1
        out.append((mod, ref, title, len(facts), by))
    return out


# ---- lock, idle gate, tunnel (DCS4) -----------------------------------------------------------------------------

def acquire():
    import gpu_queue as Q  # pid_alive only; Q.lock_holder would log into gpu-Gaia's log
    try:
        h = json.loads(LOCK.read_text(encoding="utf-8"))
    except FileNotFoundError:
        h = None
    except (json.JSONDecodeError, OSError):
        h = {}
    if h is not None:
        if Q.pid_alive(h.get("pid")):
            return h
        log(f"LOCK stale (holder {h.get('lane')} pid {h.get('pid')} dead): deleted")
        LOCK.unlink(missing_ok=True)
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return {"lane": "?", "pid": "?"}
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"lane": LANE, "pid": os.getpid(), "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, f)
    return None


def release():
    try:
        d = json.loads(LOCK.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return
    if d.get("lane") == LANE and d.get("pid") == os.getpid():
        LOCK.unlink(missing_ok=True)
        log("LOCK released")


def gate(checks=5, pct=10, poll=60):
    """True after `checks` polls <= pct, `poll` s apart; False at the first busy/unknown reading."""
    import lessons as L
    for i in range(checks):
        u = L.gpu_util()
        if u is None or u > pct:
            log(f"GATE DCS4 GPU {u}% busy")
            return False
        log(f"GATE DCS4 GPU {u}% (idle {i + 1}/{checks})")
        if i < checks - 1:
            time.sleep(poll)
    return True


def take_gpu():
    said = None
    while True:
        h = acquire()
        if h is None:
            log(f"LOCK taken by {LANE} pid {os.getpid()}")
            if gate():
                return
            release()
        elif said != (h.get("lane"), h.get("pid")):
            log(f"WAIT lock held by {h.get('lane')} pid {h.get('pid')}")
            said = (h.get("lane"), h.get("pid"))
        time.sleep(60)


def tunnel():
    import lessons as L

    def up():
        with socket.socket() as s:
            s.settimeout(2)
            return s.connect_ex(("127.0.0.1", PORT)) == 0
    if up():
        return None
    p = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-N", "-L", f"{PORT}:127.0.0.1:11434", L.DCS4],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    for _ in range(20):
        time.sleep(1)
        if up():
            log(f"TUNNEL 127.0.0.1:{PORT} -> dcs4 (pid {p.pid})")
            return p
    p.terminate()
    raise SystemExit("ollama tunnel did not come up")


def reembed(con, refs, modules):
    """Facts of `refs` changed: drop their facts:<ref> embed rows (chunk i = i-th fact), embed.py re-adds them."""
    if not refs:
        return 0
    frefs = [f"facts:{r}" for r in refs]

    def tx():
        n = con.execute("DELETE FROM embed WHERE model=? AND ref IN (%s)" % ",".join("?" * len(frefs)),
                        [D.EMBED_MODEL] + frefs).rowcount
        con.commit()
        return n
    n = db_retry(tx)
    log(f"EMBED deleted {n} stale rows of {' '.join(frefs)}")
    # embed.py --refs reads ref_text(), which has no text for facts: refs; --course builds them from the dossier
    # and embeds only what is missing (transcripts stay as they are)
    env = dict(os.environ, OLLAMA_HOST=f"http://127.0.0.1:{PORT}")
    with open(CORPUS_ROOT / "verify-embed.log", "a", encoding="utf-8") as f:
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("embed.py")), "--course", "--modules",
                            ",".join(map(str, modules)), "--keep-alive", KEEP_ALIVE], env=env, stdout=f,
                           stderr=subprocess.STDOUT, cwd=Path(__file__).resolve().parents[1])
    log(f"EMBED exit {p.returncode} (log verify-embed.log)")
    return p.returncode


# ---- CLI --------------------------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db")
    ap.add_argument("--model", default=MODEL, help="model of the describe rows to check")
    ap.add_argument("--check-model", help="checking model (default: --model), e.g. qwen3:32b")
    ap.add_argument("--modules", type=lambda s: tuple(int(x) for x in s.split(",")), default=MODULES)
    ap.add_argument("--refs", type=lambda s: [x for x in s.split(",") if x], help="only these lesson refs")
    ap.add_argument("--parallel", type=int, default=1)
    ap.add_argument("--redo", action="store_true", help="also re-check facts already marked supported")
    ap.add_argument("--counts", action="store_true", help="print per-lesson fact counts and exit (no model)")
    ap.add_argument("--no-embed", action="store_true")
    ap.add_argument("--guard-only", action="store_true", help="negation guard only: no GPU, no Ollama, no re-embed")
    ap.add_argument("--all", action="store_true", help="--guard-only / --counts: every described lesson")
    ap.add_argument("--embed-refs", type=lambda s: [x for x in s.split(",") if x],
                    help="only re-embed the facts of these refs (gpu.lock + idle gate + tunnel)")
    a = ap.parse_args()
    if a.all:
        if not (a.guard_only or a.counts):
            raise SystemExit("--all only with --guard-only or --counts")
        a.modules = None
    elif set(a.modules) - {362, 371}:
        raise SystemExit("this lane runs on modules 362 and 371 only")
    con = common.connect(a.db)
    lessons = D.lessons(con, a.modules)
    if a.counts:
        for mod, ref, title, n, by in counts(con, a.modules, a.model):
            print(f"{mod} {ref} {title}: {n} facts {by}")
        return
    refs = [ref for ref, _, _, _ in lessons if not a.refs or ref in a.refs]
    if a.guard_only:
        g = guard_refs(con, refs, a.model)
        print(f"guarded={g['guarded']} dropped={g['dropped']} changed={','.join(g['changed']) or '-'}")
        return
    if a.embed_refs:
        take_gpu()
        tun = None
        try:
            tun = tunnel()
            rc = reembed(con, a.embed_refs, a.modules)
        finally:
            release()
            if tun and tun.poll() is None:
                tun.terminate()
                log("TUNNEL stopped")
        raise SystemExit(rc)
    take_gpu()
    tun = None
    try:
        tun = tunnel()
        common.OLLAMA = f"http://127.0.0.1:{PORT}"
        import requests
        have = {m.get("name") for m in requests.get(f"{common.OLLAMA}/api/tags", timeout=30).json().get("models", [])}
        if (a.check_model or a.model) not in have:  # a missing model would turn every fact "unverified"
            log(f"ABORT model {a.check_model or a.model} not on DCS4 Ollama (have: {', '.join(sorted(have))})")
            raise SystemExit(2)
        log(f"START {len(refs)} lessons, describe {a.model}, check {a.check_model or a.model}, parallel {a.parallel}, redo={a.redo}")
        t0 = time.time()
        s = verify_refs(con, refs, a.model, a.parallel, redo=a.redo, check_model=a.check_model)
        log(f"verified={s['verified']} kept={s['kept']} dropped={s['dropped']} unverified={s['unverified']} "
            f"changed={','.join(s['changed']) or '-'} in {time.time() - t0:.0f}s")
        rc = 0 if a.no_embed else reembed(con, s["changed"], a.modules)
    finally:
        release()
        if tun and tun.poll() is None:
            tun.terminate()
            log("TUNNEL stopped")
    for mod, ref, title, n, by in counts(con, a.modules, a.model):
        print(f"{mod} {ref} {title}: {n} facts {by}")
    print(f"verified={s['verified']} kept={s['kept']} dropped={s['dropped']}")
    if rc:
        raise SystemExit(rc)


if __name__ == "__main__":
    main()
