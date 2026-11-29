"""gpu_queue: lock, idle gate, batch pick, status. No pytest on Note5: `python tests/test_gpu_queue.py` runs all."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import gpu_queue as G  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="kas-gq-"))
G.LOG = TMP / "gpu-queue.log"


def row(lid, slug="modulos-mentoria-dza", mod=400, dur=600, sha=None):
    sha = sha or f"{lid:016x}" + "0" * 48
    return {"status": "ok", "audio": sha[:16] + ".opus", "sha256": sha, "duration_s": dur,
            "lesson": {"id": lid, "slug": slug, "module": {"id": mod}}}


def test_lock_exclusive_and_release():
    lock = TMP / "a.lock"
    assert G.acquire(lock)
    assert not G.acquire(lock)  # held by this live pid
    assert G.lock_holder(lock)["lane"] == G.LANE
    G.release(lock)
    assert not lock.exists()


def test_lock_held_by_other_live_lane_is_kept():
    lock = TMP / "b.lock"
    lock.write_text(json.dumps({"lane": "label-Lara", "pid": os.getppid(), "started": "x"}))
    assert not G.acquire(lock)
    G.release(lock)  # not ours: untouched
    assert lock.exists()
    lock.unlink()


def test_stale_lock_deleted_and_logged():
    lock = TMP / "c.lock"
    lock.write_text(json.dumps({"lane": "label-Lara", "pid": 999999, "started": "x"}))
    assert G.lock_holder(lock) is None and not lock.exists()
    assert "stale" in G.LOG.read_text(encoding="utf-8")
    assert G.acquire(lock)
    G.release(lock)


def test_idle_gate_needs_consecutive_quiet_checks():
    seq = iter([5, 50, 3, 4, None, 1, 2, 3, 4, 5])
    calls = []
    G.idle_gate(util=lambda: (calls.append(1), next(seq))[1], checks=5, pct=10, poll=0, sleep=lambda s: None)
    assert len(calls) == 10  # 5,(50 reset),3,4,(None reset),1..5


def test_pick_batch_limits():
    rows = [row(i, dur=900) for i in range(1, 8)]
    assert len(G.pick_batch(rows)) == 4  # 4 x 15 min = 60 min
    assert len(G.pick_batch([row(i, dur=60) for i in range(1, 20)])) == 10
    assert len(G.pick_batch([row(1, dur=9000), row(2)])) == 1  # one long file still runs alone
    assert G.pick_batch([]) == []


def test_pending_order_skip_and_done():
    tdir = TMP / "t1"
    tdir.mkdir()
    rows = [row(5, slug="imersao-turma38-mentoriadza"), row(4, slug="imersao-turma39-mentoriadza"),
            row(3, mod=362), row(2), row(1, mod=371), row(6)]
    (tdir / f"{G.stem(rows[3])}.json").write_text("{}")  # lesson 2 done
    got = [r["lesson"]["id"] for r in G.pending_transcribe(rows, tdir)]
    assert got == [6, 4, 5]
    assert [r["lesson"]["id"] for r in G.pending_transcribe(rows, tdir, failed={G.stem(rows[5])})] == [4, 5]


def test_status_counts():
    tdir, db = TMP / "t2", TMP / "kas.db"
    tdir.mkdir()
    rows = [row(1), row(2), row(3, slug="imersao-turma39-mentoriadza"), row(4, slug="imersao-turma38-mentoriadza")]
    for r in rows[:3]:
        (tdir / f"{G.stem(r)}.json").write_text("{}")
    (tdir / f"{G.stem(rows[2])}.diar.json").write_text("{}")
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE items (kind TEXT, path TEXT)")
    con.executemany("INSERT INTO items VALUES ('transcript', ?)", [(f"transcripts/{G.stem(r)}.txt",) for r in rows[1:3]])
    con.commit()
    con.close()
    s = G.status(rows, tdir, db)
    assert s["transcribed"] == (2, 4)  # 1 has json but no item, 4 nothing
    assert s["diarized"] == (1, 1)    # 4 has no transcript yet
    assert s["pending"] == 1


def test_db_retry():
    n = []

    def flaky():
        n.append(1)
        if len(n) < 3:
            raise sqlite3.OperationalError("database is locked")
        return "ok"
    G.DB_WAIT = 0
    assert G.db_retry(flaky) == "ok" and len(n) == 3


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} passed")
