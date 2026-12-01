"""PLAN step 4: labeled facts per course lesson (local Ollama qwen3:14b), plus a cited fact query.

Course-auction variant of describe.py. One `describe` row per transcript item ref:
summary (2-4 sentences), key_points (<= 5), dossier = {category: [{text, lesson, t}]}, model.
client / gtm_value / company stay empty. Resumable: refs already described, and transcripts whose
content SHA-256 was already described, are skipped (unless --redo).

  python kas/describe_course.py                       # describe modules 362 + 371 (waits for DCS4 GPU idle)
  python kas/describe_course.py --stats
  python kas/describe_course.py query "desocupação" --k 10 [--check]

Ollama: OLLAMA_HOST (e.g. an ssh tunnel to DCS4, http://127.0.0.1:11435). Never a paid API.
"""
import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Run, chat_json, connect, now  # noqa: E402

MODEL = "qwen3:14b"
EMBED_MODEL = "bge-m3"
MODULES = (362, 371)
MAX_INPUT = 14000
MAX_PARALLEL = 2
KEEP_ALIVE = "5m"
# Output cap per part (gpu-Gaia 2026-12-01): chat_json's default 2500 cut long immersion parts mid-JSON
# ("Unterminated string", item:433/466/469). Measured on all 15 parts of item:433: max output 3408, max prompt 6877,
# max prompt + output 8913 tokens (+15 % = 10250 <= num_ctx 12288; 14b stays 100 % GPU).
NUM_PREDICT = int(os.environ.get("KAS_DESCRIBE_NUM_PREDICT", "5000"))
CATEGORIES = ["concepts", "legal_refs", "procedures", "checklists", "figures", "risks", "examples"]
STAMP = re.compile(r"^\[(\d+):(\d\d)(?:[^\]]*)\]\s*")

SYSTEM = (
    "Você é um analista que cataloga um curso sobre leilões de imóveis (extrajudicial, judicial, Caixa/CEF, "
    "desocupação). Responda sempre em português do Brasil, apenas com o JSON pedido.\n"
    "Regras:\n"
    "- Use somente fatos ditos na transcrição. Nunca invente leis, números de artigo, valores, prazos ou datas; "
    "cite uma lei ou artigo só se o número aparece no texto.\n"
    "- Cada linha da transcrição começa com [mm:ss]. Em cada fato, t = o [mm:ss] exato da linha de onde o fato vem "
    "(copie um carimbo que existe no texto).\n"
    "- Em cada fato, quote = trecho literal de 4 a 15 palavras copiado dessa linha, sem mudar nenhuma palavra. "
    "Fato sem trecho literal que o comprove não entra.\n"
    "- Não acrescente nada que a aula não diz: nenhum item de checklist, passo de procedimento, prazo ou conselho "
    "que não seja falado na aula, mesmo que seja comum no assunto. Não generalize nem exagere o que foi dito.\n"
    "- summary: 2 a 4 frases curtas sobre o que a aula ensina.\n"
    "- key_points: até 5 itens curtos.\n"
    "- facts, por categoria (listas vazias se não houver):\n"
    "  concepts: definições e conceitos; legal_refs: leis, artigos, normas e regras jurídicas citadas; "
    "procedures: passos e procedimentos; checklists: itens a verificar (edital, matrícula, débitos); "
    "figures: números, valores, percentuais, prazos citados; risks: riscos, armadilhas e cuidados; "
    "examples: casos e exemplos contados.\n"
    "- Cada fato é uma frase completa e autoexplicativa, sem repetir outro fato.\n"
)

FACT = {"type": "object", "properties": {"text": {"type": "string"}, "t": {"type": "string"}, "quote": {"type": "string"}},
        "required": ["text", "t", "quote"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
        "facts": {"type": "object", "properties": {c: {"type": "array", "items": FACT, "maxItems": 8} for c in CATEGORIES},
                  "required": CATEGORIES},
    },
    "required": ["summary", "key_points", "facts"],
}


def secs(t):
    m = re.match(r"^\s*\[?(\d+):(\d\d)", t or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


QUOTE_WINDOW = 60   # a fact's quote must be in the transcript within +-60 s of its t
QUOTE_MIN_WORDS = 3


def fold(s):
    """Accent- and case-folded words, single spaces (quote matching)."""
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def quote_stamp(part, s, quote):
    """Stamp (seconds) of the line where `quote` starts, searching the lines within +-QUOTE_WINDOW of s; None if absent."""
    q = fold(quote)
    if len(q.split()) < QUOTE_MIN_WORDS:
        return None
    joined, starts = "", []
    for x, line in part:
        if abs(x - s) <= QUOTE_WINDOW:
            starts.append((len(joined), x))
            joined += fold(STAMP.sub("", line)) + " "
    i = joined.find(q)
    if i < 0:
        return None
    return max(x for off, x in starts if off <= i)


def mmss(s):
    return f"{s // 60:02d}:{s % 60:02d}"


def clean_lines(text):
    """Transcript lines as (seconds, '[mm:ss] text'); lines without a stamp keep the previous one."""
    out, last = [], 0
    for line in (text or "").splitlines():
        m = STAMP.match(line)
        if m:
            last = int(m.group(1)) * 60 + int(m.group(2))
            line = f"[{m.group(1)}:{m.group(2)}] " + line[m.end():]
        if line.strip():
            out.append((last, line))
    return out


def last_stamp(text):
    lines = clean_lines(text)
    return max((s for s, _ in lines), default=0)


def split_long(lines, size=MAX_INPUT):
    """Lines longer than `size` (one diarized speaker turn can be 38k chars, item:497) cut on word boundaries into
    pieces of <= size characters; each piece keeps the line's [mm:ss] stamp. Shorter lines pass unchanged."""
    out = []
    for s, line in lines:
        if len(line) + 1 <= size:
            out.append((s, line))
            continue
        m = STAMP.match(line)
        prefix, body = (line[:m.end()], line[m.end():]) if m else ("", line)
        room = max(1, size - len(prefix) - 1)
        cur = ""
        for w in body.split(" "):
            while len(w) > room:  # a single "word" longer than a piece: hard cut
                if cur:
                    out.append((s, prefix + cur))
                    cur = ""
                out.append((s, prefix + w[:room]))
                w = w[room:]
            if cur and len(cur) + 1 + len(w) > room:
                out.append((s, prefix + cur))
                cur = w
            else:
                cur = f"{cur} {w}" if cur else w
        if cur:
            out.append((s, prefix + cur))
    return out


def parts(lines, size=MAX_INPUT):
    """Split on line boundaries at `size` characters (giant lines cut first, see split_long)."""
    res, cur, n = [], [], 0
    for s, line in split_long(lines):  # giant lines only (> MAX_INPUT); packing at size as before
        if cur and n + len(line) + 1 > size:
            res.append(cur)
            cur, n = [], 0
        cur.append((s, line))
        n += len(line) + 1
    if cur:
        res.append(cur)
    return res


def lessons(con, modules=MODULES):
    """[(ref, title, module_id, text)] for transcript items of the given modules (None = all)."""
    out = []
    for iid, extra in con.execute("SELECT id, extra FROM items WHERE kind='transcript' AND dup_of IS NULL ORDER BY id"):
        le = json.loads(extra or "{}").get("lesson") or {}
        mod = (le.get("module") or {}).get("id")
        if modules is None or mod in modules:  # None = every registered transcript (--all)
            ref = f"item:{iid}"
            r = con.execute("SELECT text FROM content WHERE ref=? LIMIT 1", (ref,)).fetchone()
            out.append((ref, le.get("title") or ref, mod, r[0] if r else ""))
    return out


def sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def label_part(title, part, model):
    stamps = sorted({s for s, _ in part})
    user = f"Aula: {title}\n\nTranscrição:\n" + "\n".join(l for _, l in part) + "\n\nExtraia o JSON pedido."
    out, res = chat_json(model, SYSTEM, user, SCHEMA, num_ctx=12288, num_predict=NUM_PREDICT, keep_alive=KEEP_ALIVE)
    facts, bad = {c: [] for c in CATEGORIES}, {"t": 0, "quote": 0}
    for c in CATEGORIES:
        for f in (out.get("facts") or {}).get(c) or []:
            text, s = STAMP.sub("", (f.get("text") or "").strip()).strip(), secs(f.get("t"))
            if not text:
                continue
            if s is None or s < stamps[0] or s > stamps[-1]:
                bad["t"] += 1  # a t outside this part's stamps cannot be cited: drop the fact
                continue
            q = quote_stamp(part, s, f.get("quote") or "")
            if q is None:
                bad["quote"] += 1  # no verbatim quote within +-60 s of t: ungrounded, drop
                continue
            # t = the line where the quote starts (fixes drift inside the window)
            facts[c].append({"text": text, "lesson": title, "t": mmss(q), "quote": (f.get("quote") or "").strip()})
    return out, facts, bad, res


MIN_FACTS = 3  # fewer grounded facts than this: label the lesson once more and keep the richer result


def describe_lesson(ref, title, text, model):
    t0 = time.time()
    best = None
    for _ in range(2):  # sampling at temperature 0.2 sometimes returns empty lists (11.4: 0 facts, then 14)
        res = label_lesson(title, text, model)
        n = sum(len(v) for v in res[2].values())
        if best is None or n > best[0]:
            best = (n, res)
        if n >= MIN_FACTS:
            break
    summary, points, merged, bad = best[1]
    return ref, summary, points, merged, bad, time.time() - t0


def label_lesson(title, text, model):
    summaries, points, merged, bad, seen = [], [], {c: [] for c in CATEGORIES}, {"t": 0, "quote": 0}, set()
    for part in parts(clean_lines(text)):
        out, facts, b, _ = label_part(title, part, model)
        bad = {k: bad[k] + b[k] for k in bad}
        summaries.append((out.get("summary") or "").strip())
        points += [p for p in out.get("key_points") or [] if p and p not in points]
        for c in CATEGORIES:
            for f in facts[c]:
                if f["text"] not in seen:  # merge parts, drop exact duplicate texts
                    seen.add(f["text"])
                    merged[c].append(f)
    return " ".join(s for s in summaries if s), points[:5], merged, bad


def gpu_wait(checks=5, pct=10, poll=60):
    import lessons as L
    quiet = 0
    while quiet < checks:
        u = L.gpu_util()
        quiet = quiet + 1 if u is not None and u <= pct else 0
        print(f"{time.strftime('%H:%M:%S')} DCS4 GPU {u}% (idle {quiet}/{checks})", flush=True)
        if quiet < checks:
            time.sleep(poll)


def cmd_describe(con, a):
    todo = lessons(con, a.modules)
    have = {r[0] for r in con.execute("SELECT ref FROM describe WHERE model=?", (a.model,))}
    done_sha = {sha(t) for ref, _, _, t in todo if ref in have}
    jobs, skipped = [], 0
    for ref, title, _, text in todo:
        if not text.strip() or (a.refs and ref not in a.refs):
            continue
        if not a.redo and (ref in have or sha(text) in done_sha):
            skipped += 1
            continue
        jobs.append((ref, title, text))
        done_sha.add(sha(text))  # SHA-256 dedup within this run too
    if a.limit:
        jobs = jobs[: a.limit]
    print(f"{len(jobs)} lessons to describe ({skipped} already described or duplicate), {a.model}, parallel {a.parallel}")
    if not jobs:
        return
    if not a.no_gpu_wait:
        gpu_wait()
    run = Run(con, "4-describe-course", f"{len(jobs)} lessons, {a.model}")
    lat, drops = [], {"t": 0, "quote": 0}
    with ThreadPoolExecutor(max_workers=max(1, min(a.parallel, MAX_PARALLEL))) as ex:
        futs = [ex.submit(describe_lesson, ref, title, text, a.model) for ref, title, text in jobs]
        for f in as_completed(futs):
            try:
                ref, summary, points, facts, bad, s = f.result()
            except Exception as e:
                print(f"FAIL: {type(e).__name__}: {e}"[:300], flush=True)
                run.beat(failed=1)
                continue
            n = sum(len(v) for v in facts.values())
            con.execute("INSERT OR REPLACE INTO describe (ref, summary, client, key_points, gtm_value, dossier, model, reviewed, at) "
                        "VALUES (?,?,NULL,?,NULL,?,?,0,?)",
                        (ref, summary, json.dumps(points, ensure_ascii=False), json.dumps(facts, ensure_ascii=False), a.model, now()))
            con.commit()
            lat.append(s)
            run.beat(done=1)
            drops = {k: drops[k] + bad[k] for k in drops}
            print(f"{ref} {n} facts, dropped {bad['t']} (t outside lesson) + {bad['quote']} (quote not in transcript "
                  f"+-{QUOTE_WINDOW} s), {s:.0f}s", flush=True)
    run.end(f"{len(lat)} done, {run.failed} failed, dropped {drops}, p50 {statistics.median(lat) if lat else 0:.0f}s")
    print(f"described {len(lat)}, failed {run.failed}, dropped_t={drops['t']} dropped_quote={drops['quote']}")


def cmd_stats(con, a):
    todo = lessons(con, a.modules)
    rows = {r[0]: r for r in con.execute("SELECT ref, dossier FROM describe WHERE model=?", (a.model,))}
    n_desc = 0
    for ref, title, mod, _ in todo:
        if ref in rows:
            n_desc += 1
            d = json.loads(rows[ref][1] or "{}")
            counts = {c: len(d.get(c) or []) for c in CATEGORIES}
            print(f"{mod} {title}: {sum(counts.values())} facts {counts}")
        else:
            print(f"{mod} {title}: not described")
    print(f"lessons_described={n_desc} of {len(todo)}")


def fact_rows(con, modules=MODULES):
    """[(ref, title, module, i, category, fact)] in a stable order: chunk i of embed ref 'facts:<ref>'."""
    out = []
    for ref, title, mod, _ in lessons(con, modules):
        r = con.execute("SELECT dossier FROM describe WHERE ref=? AND model=?", (ref, MODEL)).fetchone()
        if not r:
            continue
        d, i = json.loads(r[0] or "{}"), 0
        for c in CATEGORIES:
            for f in d.get(c) or []:
                out.append((ref, title, mod, i, c, f))
                i += 1
    return out


def cmd_query(con, a):
    import numpy as np
    import embed as E
    rows = con.execute("SELECT ref, chunk, vec FROM embed WHERE model=? AND ref LIKE 'facts:%'", (EMBED_MODEL,)).fetchall()
    if not rows:
        raise SystemExit("no fact embeddings yet (run: python kas/embed.py --course)")
    facts = {(f"facts:{ref}", i): (ref, title, mod, c, f) for ref, title, mod, i, c, f in fact_rows(con, a.modules)}
    rows = [r for r in rows if (r[0], r[1]) in facts]
    qv = np.array(E.embed([a.query], EMBED_MODEL, keep_alive=KEEP_ALIVE)[0], dtype=np.float32)
    mat = np.stack([np.frombuffer(r[2], dtype=np.float32) for r in rows])
    sims = mat @ qv / (np.linalg.norm(mat, axis=1) * np.linalg.norm(qv) + 1e-9)
    texts = {ref: t for ref, _, _, t in lessons(con, a.modules)}
    ok = bad = 0
    for i in np.argsort(-sims)[: a.k]:
        ref, title, mod, c, f = facts[(rows[i][0], rows[i][1])]
        print(f"{title} @{f['t']}  {f['text']}  [{c}]")
        if a.check:
            if (secs(f["t"]) or 0) <= last_stamp(texts[ref]) and secs(f["t"]) is not None:
                ok += 1
            else:
                bad += 1
                print(f"  INVALID: @{f['t']} is after the last stamp @{mmss(last_stamp(texts[ref]))} of {title}")
    if a.check:
        print(f"citations_valid={ok} of {ok + bad}")
        if bad:
            raise SystemExit(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="describe", choices=["describe", "query"])
    ap.add_argument("text", nargs="?", help="query text")
    ap.add_argument("--db")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--modules", type=lambda s: tuple(int(x) for x in s.split(",")), default=MODULES)
    ap.add_argument("--all", action="store_true", help="every registered transcript, not only --modules (stats, describe, query)")
    ap.add_argument("--refs", type=lambda s: set(s.split(",")), help="only these refs, e.g. item:13,item:19")
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--no-gpu-wait", action="store_true", help="skip the DCS4 GPU-idle wait (only right after a passing check)")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--check", action="store_true", help="query: every @mm:ss must be <= the lesson's last stamp")
    a = ap.parse_args()
    if a.all:
        a.modules = None
    con = connect(a.db)
    if a.stats:
        return cmd_stats(con, a)
    if a.cmd == "query":
        if not a.text:
            ap.error("query needs a text")
        a.query = a.text
        return cmd_query(con, a)
    return cmd_describe(con, a)


if __name__ == "__main__":
    main()
