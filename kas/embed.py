"""Step 5.6a: bge-m3 search embeddings for every kept ref, chunked, into the `embed` table.

  python tools/index/local/embed.py                    # embed what is missing (resumable)
  python tools/index/local/embed.py --query "proposta migração Microsoft 365" --k 5
"""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Run, connect, ollama, ref_meta, ref_text, work_refs  # noqa: E402

MODEL = "bge-m3"
CHUNK, OVERLAP, BATCH = 1500, 200, 16
MAX_CHUNKS = 200


def chunks(text):
    text = " ".join(text.split())
    out, i = [], 0
    while i < len(text) and len(out) < MAX_CHUNKS:
        out.append(text[i:i + CHUNK])
        i += CHUNK - OVERLAP
    return out


def embed(texts, model):
    return ollama("/api/embed", {"model": model, "input": texts, "keep_alive": "30m"})["embeddings"]


def pack(v):
    return struct.pack(f"{len(v)}f", *v)


def search(con, q, k, model):
    import numpy as np

    qv = np.array(embed([q], model)[0], dtype=np.float32)
    rows = con.execute("SELECT ref, chunk, dim, vec, text FROM embed WHERE model=?", (model,)).fetchall()
    if not rows:
        print("no embeddings yet")
        return
    mat = np.stack([np.frombuffer(r["vec"], dtype=np.float32) for r in rows])
    sims = mat @ qv / (np.linalg.norm(mat, axis=1) * np.linalg.norm(qv) + 1e-9)
    best = {}
    for i in np.argsort(-sims):
        ref = rows[i]["ref"]
        if ref not in best:
            best[ref] = (float(sims[i]), rows[i]["text"][:160])
        if len(best) >= k:
            break
    for ref, (s, t) in best.items():
        print(f"{s:.3f}  {ref}  {ref_meta(con, ref).get('name')}\n       {t}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--query")
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    con = connect(a.db)
    if a.query:
        return search(con, a.query, a.k, a.model)
    have = {r[0] for r in con.execute("SELECT DISTINCT ref FROM embed WHERE model=?", (a.model,))}
    todo = [r for r in work_refs(con) if r not in have][: a.limit or None]
    run = Run(con, "5-embed", f"{len(todo)} refs, {a.model}")
    for ref in todo:
        text = ref_text(con, ref)
        if not text or not text.strip():
            continue
        parts = chunks(text)
        try:
            vecs = []
            for i in range(0, len(parts), BATCH):
                vecs += embed(parts[i:i + BATCH], a.model)
        except Exception as e:
            print(f"FAIL {ref}: {e}")
            run.beat(failed=1)
            continue
        con.executemany(
            "INSERT OR REPLACE INTO embed (ref, chunk, model, dim, vec, text) VALUES (?,?,?,?,?,?)",
            [(ref, i, a.model, len(v), pack(v), t) for i, (v, t) in enumerate(zip(vecs, parts))],
        )
        con.commit()
        run.beat(done=1)
    run.end()
    print(f"embedded {run.done}, failed {run.failed}")


if __name__ == "__main__":
    main()
