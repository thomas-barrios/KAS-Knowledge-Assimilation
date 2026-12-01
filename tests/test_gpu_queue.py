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
G.END = TMP / "END.json"  # never the corpus END.json
G.LOCK = TMP / "gpu.lock"  # never the corpus gpu.lock
G.HOLD = TMP / "gpu.hold"  # never the corpus gpu.hold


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



def test_hold_lock_survives_stop_exit_and_is_taken_over_by_own_lane():
    try:
        G.HOLD.write_text("waiting for Ollama back to 4 slots", encoding="utf-8")
        assert G.acquire()
        G.release()                                       # e.g. the STOP exit while gpu.hold exists
        d = json.loads(G.LOCK.read_text(encoding="utf-8"))
        assert d["lane"] == G.LANE and d["hold"] is True and d["reason"] and d["pid"] == os.getpid()
        d["pid"] = 999999                                  # the queue process has exited
        G.LOCK.write_text(json.dumps(d), encoding="utf-8")
        assert G.lock_holder()["hold"] is True and G.LOCK.exists()   # dead pid + hold: not stale
        G.wait_lock_free(poll=0)                           # our own hold never blocks us
        other = TMP / "other.lock"
        other.write_text(json.dumps({"lane": "verify-Vera", "pid": 999999, "hold": True}), encoding="utf-8")
        assert G.lock_holder(other) is None and not other.exists()    # hold only counts for our lane
        assert G.acquire()                                 # the restarted queue takes it over in place
        d = json.loads(G.LOCK.read_text(encoding="utf-8"))
        assert d["pid"] == os.getpid() and "hold" not in d
        assert "taken over" in G.LOG.read_text(encoding="utf-8")
        G.HOLD.unlink()
        G.release()                                        # no hold file: the lock goes as before
        assert not G.LOCK.exists()
    finally:
        G.HOLD.unlink(missing_ok=True)
        G.LOCK.unlink(missing_ok=True)



def test_crashed_queue_lock_is_a_hold_while_gpu_hold_exists_else_stale():
    dead = {"lane": G.LANE, "pid": 999999, "started": "x"}          # crash: no release(), no hold flag
    try:
        G.HOLD.write_text("hold", encoding="utf-8")
        G.LOCK.write_text(json.dumps(dead), encoding="utf-8")
        assert G.lock_holder() == dead and G.LOCK.exists()           # kept: gpu.hold exists
        G.wait_lock_free(poll=0)
        assert G.acquire() and json.loads(G.LOCK.read_text(encoding="utf-8"))["pid"] == os.getpid()
        G.LOCK.write_text(json.dumps({**dead, "lane": "verify-Vera"}), encoding="utf-8")
        assert G.lock_holder() is None and not G.LOCK.exists()       # another lane's dead lock: stale as before
        G.HOLD.unlink()
        G.LOCK.write_text(json.dumps(dead), encoding="utf-8")
        assert G.lock_holder() is None and not G.LOCK.exists()       # no gpu.hold: our dead lock is stale
    finally:
        G.HOLD.unlink(missing_ok=True)
        G.LOCK.unlink(missing_ok=True)

def test_foreign_plain_text_lock_is_stale_and_replaced_in_one_acquire():
    G.LOCK.write_text("KAS-owner-Anny hold 2026-12-01 13:36 pause for Ollama 1-slot restart", encoding="utf-8")
    try:
        assert G.acquire() and json.loads(G.LOCK.read_text(encoding="utf-8"))["pid"] == os.getpid()
    finally:
        G.release()
    assert not G.LOCK.exists()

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


def test_idle_gate_abort_on_busy():
    seq = iter([1, 2, 40])
    assert G.idle_gate(util=lambda: next(seq), checks=5, poll=0, sleep=lambda s: None, abort_on_busy=True) is False
    assert G.idle_gate(util=lambda: 0, checks=3, poll=0, sleep=lambda s: None, abort_on_busy=True) is True


def test_idle_gate_unreachable_is_not_idle():
    def boom():
        raise TimeoutError("ssh")
    seq = iter([None, boom, None, 0, 0])
    def util():
        v = next(seq)
        return v() if callable(v) else v
    sleeps = []
    assert G.idle_gate(util=util, checks=2, poll=60, sleep=sleeps.append) is True
    assert sleeps == [60, 60, 60, 60]  # polls at the normal pace, no fast loop
    assert G.idle_gate(util=lambda: None, checks=5, poll=0, sleep=lambda s: None, abort_on_busy=True) is False


def test_missing_transcript_stays_pending():
    tdir = TMP / "t5"
    tdir.mkdir()
    rows = [row(71), row(72)]
    (tdir / f"{G.stem(rows[0])}.json").write_text("{}")  # batch dropped mid-way: only the first came back
    assert [r["lesson"]["id"] for r in G.pending_transcribe(rows, tdir)] == [72]


def test_pick_batch_limits():
    assert len(G.pick_batch([row(i, dur=900) for i in range(1, 8)], max_s=3600, max_n=10)) == 4  # explicit caps
    assert len(G.pick_batch([row(i, dur=60) for i in range(1, 60)])) == 40                      # lesson cap
    assert len(G.pick_batch([row(i, dur=4 * 3600) for i in range(1, 9)])) == 3                  # 15 h audio cap
    assert len(G.pick_batch([row(1, dur=99 * 3600), row(2)])) == 1  # one long file still runs alone
    assert G.pick_batch([]) == []
    assert G.BATCH_S / 90 <= G.GPU_S  # transcribe at ~90x (measured 88-104x, supervisor 2026-11-30) <= ~10 min GPU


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


def test_pending_diarize_only_immersions_with_transcript():
    tdir = TMP / "t3"
    tdir.mkdir()
    rows = [row(1), row(2, slug="imersao-turma39-mentoriadza"), row(3, slug="imersao-turma38-mentoriadza"),
            row(4, slug="imersao-turma38-mentoriadza")]
    for r in rows[:3]:
        (tdir / f"{G.stem(r)}.json").write_text("{}")
    (tdir / f"{G.stem(rows[2])}.diar.json").write_text("{}")
    assert [r["lesson"]["id"] for r in G.pending_diarize(rows, tdir)] == [2]


def test_step4_done():
    p = TMP / "lara.md"
    p.write_text("# H\n\n## Progress\n\n- [x] 01\n- [ ] 02\n\n## Next\n\n- [ ] x\n")
    assert not G.step4_done(p)
    p.write_text("# H\n\n## Progress\n\n- [x] 01\n- [x] 02\n\n## Next\n\n- [ ] x\n")
    assert G.step4_done(p)
    assert not G.step4_done(TMP / "missing.md")


def test_course_state_ready_modules():
    tdir, db = TMP / "t4", TMP / "cs.db"
    tdir.mkdir()
    rows = [row(1, mod=500), row(2, mod=500), row(3, mod=501), row(4, mod=502, slug="imersao-turma39-mentoriadza"),
            row(5, mod=362), row(6, mod=503)]
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE items (id INTEGER, kind TEXT, path TEXT, dup_of INTEGER)")
    con.execute("CREATE TABLE describe (ref TEXT, dossier TEXT, model TEXT)")
    con.execute("CREATE TABLE embed (ref TEXT, model TEXT)")
    for r in rows[:5]:
        con.execute("INSERT INTO items VALUES (?, 'transcript', ?, NULL)", (r["lesson"]["id"], f"transcripts/{G.stem(r)}.txt"))
    con.execute("INSERT INTO describe VALUES ('item:1', '{\"concepts\": [{\"text\": \"a\"}]}', 'qwen3:14b')")
    con.execute("INSERT INTO describe VALUES ('item:3', '{\"concepts\": []}', 'qwen3:14b')")
    con.execute("INSERT INTO embed VALUES ('item:3', 'bge-m3')")
    con.commit()
    con.close()
    cs = G.course_state(rows, db, tdir)
    assert cs["describe"] == [500]          # 2 undescribed; 502 not diarized; 503 not registered; 362 skipped
    assert cs["embed"] == []                 # 501 done: no facts, transcript embedded
    assert 362 not in cs["mods"] and cs["mods"][501]["unemb"] == 0


def test_next_job_respects_stages():
    saved = {k: getattr(G, k) for k in ("pending_transcribe", "pending_diarize", "step4_done", "course_state")}
    try:
        G.pending_transcribe = lambda failed=(): [row(1)]
        G.pending_diarize = lambda failed=(): [row(2, slug="imersao-turma39-mentoriadza")]
        assert G.next_job({}, ("transcribe", "diarize"))[0] == "transcribe"
        assert G.next_job({}, ("diarize",))[0] == "diarize"
        G.step4_done = lambda: True
        G.course_state = lambda: {"describe": [500], "embed": [], "mods": {}}
        assert G.next_job({}, ("describe",)) == ("describe", [500])
        assert G.next_job({("describe", 500): 2}, ("describe",)) is None
        assert G.next_job({}, ("embed",)) is None
        assert G.next_job({}, ("transcribe", "diarize")) is not None and             G.next_job({}, ("transcribe", "diarize"))[0] != "describe"
    finally:
        for k, v in saved.items():
            setattr(G, k, v)

def _course_db(path):
    """Empty kas.db schema built from the code (db.py + repo.py migrate + common step-5 tables), so the test runs
    on a host without the live kas.db (DCS4 before the switchover)."""
    import common
    import db as DB
    import repo as R
    con = DB.connect(str(path))
    for t, c, typ in R.MIGRATE:
        if c not in {r[1] for r in con.execute(f"PRAGMA table_info({t})")}:
            con.execute(f"ALTER TABLE {t} ADD COLUMN {c} {typ}")
    con.executescript(R.TABLES)
    con.commit()
    con.close()
    common.connect(str(path)).close()
    return sqlite3.connect(path)


def test_reembed_facts_changed_fact_gets_new_row():
    import embed as E
    db = TMP / "course.db"
    con = _course_db(db)
    extra = json.dumps({"lesson": {"id": 2760, "title": "11.4", "module": {"id": 371}}})
    con.execute("INSERT INTO items (id, source_key, path, kind, extra) VALUES (19, 'curseduca:learning', "
                "'transcripts/x.txt', 'transcript', ?)", (extra,))
    con.execute("INSERT INTO content (ref, text, lang, ocr) VALUES ('item:19', '[00:01 ?] texto', 'pt', 0)")
    dossier = lambda f: json.dumps({"concepts": [{"text": f, "t": "00:01"}]})
    con.execute("INSERT INTO describe (ref, dossier, model) VALUES ('item:19', ?, 'qwen3:14b')", (dossier("fato velho"),))
    con.executemany("INSERT INTO embed (ref, chunk, model, dim, vec, text) VALUES (?, 0, 'bge-m3', 1, x'00', ?)",
                    [("item:19", "texto"), ("facts:item:19", "fato velho")])
    con.execute("UPDATE describe SET dossier=? WHERE ref='item:19'", (dossier("fato novo"),))  # verify/redo changed it
    con.commit()
    con.close()

    def inproc(stage, args, logname):
        saved = (sys.argv, E.embed)
        sys.argv, E.embed = ["embed.py"] + args[1:], lambda texts, model, keep_alive="30m": [[0.5] for _ in texts]
        try:
            E.main()
        finally:
            sys.argv, E.embed = saved
        return 0
    assert G.ref_modules(["item:19"], db) == [371]
    assert G.reembed_facts(["item:19"], db=db, runner=inproc) == 0
    con = sqlite3.connect(db)
    rows = dict(con.execute("SELECT ref, text FROM embed WHERE model='bge-m3'"))
    con.close()
    assert rows["facts:item:19"] == "fato novo" and rows["item:19"] == "texto"


def test_verify_stage_after_describe_reembeds_changed():
    db = TMP / "verify.db"
    con = _course_db(db)
    for iid, mod in ((31, 500), (32, 500), (33, 501)):
        extra = json.dumps({"lesson": {"id": iid, "title": f"L{iid}", "module": {"id": mod}}})
        con.execute("INSERT INTO items (id, source_key, path, kind, extra) VALUES (?, 'curseduca:learning', ?, "
                    "'transcript', ?)", (iid, f"transcripts/s{iid}.txt", extra))
    con.executemany("INSERT INTO describe (ref, dossier, model) VALUES (?, '{}', 'qwen3:14b')",
                    [("item:31",), ("item:33",)])  # item:32 not described yet
    con.commit()
    con.close()
    calls, reemb = [], []

    def fake_verify(c, refs):
        calls.append(sorted(refs))
        return {"verified": 3, "kept": 2, "dropped": 1, "unverified": 0, "changed": ["item:31"]}
    st = G.run_verify([500], db=db, verify=fake_verify, reembed=reemb.append)
    assert calls == [["item:31"]]           # only described lessons of the batch's modules
    assert reemb == [["item:31"]] and st["dropped"] == 1
    assert G.run_verify([502], db=db, verify=fake_verify, reembed=reemb.append)["verified"] == 0  # nothing described


def test_do_job_describe_runs_verify_then_adapts_batch():
    saved = {k: getattr(G, k) for k in ("run_describe", "run_verify", "course_state", "DESCRIBE_N")}
    order, state = [], {"undesc": 4}
    try:
        G.run_describe = lambda mods: (order.append("describe"), state.update(undesc=0))[0] or 0
        G.run_verify = lambda mods: (order.append(("verify", tuple(mods))), {"verified": 1, "changed": []})[1]
        G.course_state = lambda: {"mods": {500: {"undesc": state["undesc"], "unemb": 4}}, "describe": [], "embed": []}
        failed = {}
        G.do_job("describe", [500], failed)
        assert order == ["describe", ("verify", (500,))] and failed == {}
        assert 1 <= G.DESCRIBE_N <= 24
    finally:
        for k, v in saved.items():
            setattr(G, k, v)


def _run_gates(gate_mode):
    """Run the loop for 4 gated jobs (start ok, busy, ok, ok); return the (checks, poll) of each lock-held gate."""
    names = ["idle_gate", "next_job", "do_job", "acquire", "release", "wait_lock_free", "disk_free_gb",
             "stop_tunnel", "STOP", "GATE", "end_ready"]
    saved = {k: getattr(G, k) for k in names}
    saved_sleep = G.time.sleep
    sleeps = []
    gates, verdicts = [], iter([True, False, True, True])  # start ok, short busy, full ok, short ok
    jobs = iter([("transcribe", ["a"])] * 7)  # next_job runs before and after each passed gate

    def gate(**kw):
        if kw.get("abort_on_busy"):
            gates.append((kw.get("checks"), kw.get("poll")))
            return next(verdicts)
        return True

    try:
        G.idle_gate = gate
        G.next_job = lambda failed, stages: next(jobs, None)
        G.do_job = lambda *a: None
        G.end_ready = lambda stages: False
        G.acquire = lambda *a: True
        G.release = lambda *a: None
        G.wait_lock_free = lambda *a: None
        G.disk_free_gb = lambda: 999
        G.stop_tunnel = lambda: None
        G.STOP = TMP / "no-such.STOP"
        G.GATE = gate_mode
        G.time.sleep = lambda s: sleeps.append(s)
        G.run(idle_exit_min=0)
    finally:
        for k, v in saved.items():
            setattr(G, k, v)
        G.time.sleep = saved_sleep
    return gates, sleeps


def test_run_gate_option_short_after_own_batch_full_at_start_and_after_foreign_load():
    """--gate: start full 5x60, after our own batch short 2x15, after a busy reading full again; 15 s yield."""
    gates, sleeps = _run_gates(True)
    full, short = (G.IDLE_CHECKS, G.POLL_S), (G.SHORT_CHECKS, G.SHORT_POLL)
    assert gates == [full, short, full, short], gates
    assert G.GATE_YIELD_S in sleeps and G.YIELD_S not in sleeps


def test_run_default_no_gate_one_reading_full_gate_after_foreign_load():
    """Default (GTM gone): one reading per batch, no wait; foreign load / no reading still sends it to the full gate."""
    gates, sleeps = _run_gates(False)
    full, quick = (G.IDLE_CHECKS, G.POLL_S), (1, 0)
    assert gates == [quick, quick, full, quick], gates
    assert G.YIELD_S <= 5 and G.GATE_YIELD_S not in sleeps
    assert not G.GATE  # default restored


def test_heal_tunnel_reopens_only_on_failed_probe():
    calls = []
    assert G.heal_tunnel(probe=lambda: True, stop=lambda: calls.append("stop"), ensure=lambda: calls.append("up"))
    assert calls == []
    seq = iter([False, True])  # dead, then answers after reopen
    assert G.heal_tunnel(probe=lambda: next(seq), stop=lambda: calls.append("stop"),
                         ensure=lambda: calls.append("up") or True)
    assert calls == ["stop", "up"]
    assert "TUNNEL probe failed" in G.LOG.read_text(encoding="utf-8")


def test_tunnel_watchdog_heals_after_two_failed_probes():
    import threading
    saved = G.tunnel_ok
    probes = iter([True, False, True, False, False, True])
    evt, heals = threading.Event(), []

    def probe(timeout=None):
        v = next(probes, None)
        if v is None:
            evt.set()
            return True
        return v
    try:
        G.tunnel_ok = probe
        G.tunnel_watchdog(evt, every=0, fails=2, heal=lambda: heals.append(1))
    finally:
        G.tunnel_ok = saved
    assert heals == [1]  # one failure alone never heals; two in a row do


def test_unverified_facts_counts_check_unverified():
    db = TMP / "uv.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE describe (ref TEXT, model TEXT, dossier TEXT)")
    d1 = {"procedimento": [{"text": "a", "check": "unverified"}, {"text": "b", "check": "supported"}],
          "prazo": [{"text": "c", "check": "unverified"}]}
    con.execute("INSERT INTO describe VALUES (?,?,?)", ("item:1", G.DESCRIBE_MODEL, json.dumps(d1)))
    con.execute("INSERT INTO describe VALUES (?,?,?)", ("item:2", "other", json.dumps(d1)))
    con.commit()
    con.close()
    assert G.unverified_facts(db) == 2


# ---- end chain (plan 04) ----------------------------------------------------------------------------------------

def _end_db(name="end.db"):
    db = TMP / name
    con = _course_db(db)
    for iid, mod in ((41, 500), (42, 362), (43, 501)):
        extra = json.dumps({"lesson": {"id": iid, "title": f"L{iid}", "module": {"id": mod}}})
        con.execute("INSERT INTO items (id, source_key, path, kind, extra) VALUES (?, 'curseduca:learning', ?, "
                    "'transcript', ?)", (iid, f"transcripts/s{iid}.txt", extra))
    con.executemany("INSERT INTO describe (ref, dossier, model) VALUES (?, '{}', 'qwen3:14b')",
                    [("item:41",), ("item:42",)])  # item:43 not described
    con.commit()
    con.close()
    return db


def test_end_chain_runs_all_steps_in_order_and_writes_end_json():
    db, end = _end_db(), TMP / "END-a.json"
    calls, verified, reemb = [], [], []

    def capture(name, args):
        calls.append((name, args))
        if name == "guard":
            return 0, "GUARD item:42 dropped=1: x\nguarded=12 dropped=1 changed=item:42\n"
        if name == "cite":
            return 1, "cite: no citation found\n"
        return 0, f"{name} ok\n"

    def verify(con, refs):
        verified.append(list(refs))
        return {"verified": 4, "kept": 3, "dropped": 1, "unverified": 0, "changed": ["item:41"]}
    res = G.run_end(db=db, capture=capture, verify=verify, reembed=reemb.append, end_path=end)
    assert verified == [["item:41", "item:42"]]            # every described lesson, 362 included, not item:43
    assert reemb == [["item:41"], ["item:42"]]             # verify's changed, then the guard's changed
    assert [c[0] for c in calls] == ["guard", "counts", "cite", "query"]
    assert calls[0][1][:3] == ["verify_facts.py", "--guard-only", "--all"]
    assert calls[1][1][-2:] == ["counts", "--strict"] and calls[2][1][-3:] == ["cite", "--n", "10"]
    assert calls[3][1][:2] == ["describe_course.py", "query"] and "--check" in calls[3][1] and G.END_QUERY in calls[3][1]
    saved = json.loads(end.read_text(encoding="utf-8"))
    assert [x["step"] for x in saved["steps"]] == ["verify_all", "guard_all", "reembed_guard", "counts_strict",
                                                   "cite_10", "query_check"]
    assert saved["ok"] is False and saved["steps"][4]["exit"] == 1    # a failed step is recorded, chain goes on
    assert saved["steps"][0]["lessons"] == 2 and saved["steps"][2]["refs"] == 1
    assert res == saved


def test_end_chain_records_a_crashing_step_and_goes_on():
    db, end = _end_db("end-b.db"), TMP / "END-b.json"

    def verify(con, refs):
        raise RuntimeError("ollama gone")
    res = G.run_end(db=db, capture=lambda n, a: (0, "guarded=0 dropped=0 changed=-"), verify=verify,
                    reembed=lambda refs: 0, end_path=end)
    assert res["steps"][0]["exit"] == 1 and "ollama gone" in res["steps"][0]["error"]
    assert all(x["exit"] == 0 for x in res["steps"][1:]) and res["steps"][2]["refs"] == 0
    assert end.exists()


def test_changed_parse():
    assert G._changed("x\nguarded=3 dropped=0 changed=-\n") == []
    assert G._changed("guarded=3 dropped=2 changed=item:1,item:2") == ["item:1", "item:2"]
    assert G._changed("Traceback ...") == []


def test_end_ready_needs_both_stages_step4_and_no_end_json():
    G.END.unlink(missing_ok=True)
    assert G.end_ready(G.STAGES, done=lambda: True)
    assert not G.end_ready(("transcribe", "diarize"), done=lambda: True)
    assert not G.end_ready(G.STAGES, done=lambda: False)
    G.END.write_text("{}")
    try:
        assert not G.end_ready(G.STAGES, done=lambda: True)
    finally:
        G.END.unlink()


def test_run_runs_end_chain_once_under_own_lock_then_exits():
    names = ["idle_gate", "next_job", "end_ready", "run_end", "disk_free_gb", "stop_tunnel", "STOP", "do_job", "end_guard"]
    saved = {k: getattr(G, k) for k in names}
    seen = []
    try:
        G.idle_gate = lambda **kw: True
        G.next_job = lambda failed, stages: None
        G.end_ready = lambda stages: True
        G.run_end = lambda: seen.append(G.lock_holder())
        G.do_job = lambda *a: seen.append("job")
        G.end_guard = lambda: (0, 0)
        G.disk_free_gb = lambda: 999
        G.stop_tunnel = lambda: None
        G.STOP = TMP / "no-such.STOP"
        G.run(idle_exit_min=0)
        assert len(seen) == 1 and seen[0]["lane"] == G.LANE and seen[0]["pid"] == os.getpid()
        assert not G.LOCK.exists()                           # freed after the chain
        seen.clear()
        G.run(idle_exit_min=0, end=False)                    # --no-end: plain exit on no work
        assert seen == []
    finally:
        for k, v in saved.items():
            setattr(G, k, v)



def test_end_chain_keeps_lock_while_gpu_hold_exists():
    names = ["idle_gate", "next_job", "end_ready", "run_end", "disk_free_gb", "stop_tunnel", "STOP", "do_job",
             "end_guard", "hold_lock"]
    saved = {k: getattr(G, k) for k in names}
    seen, polls = [], []
    real_hold = G.hold_lock

    def sleep(s):  # the hold file goes away on the 3rd poll; the lock must be ours on every poll
        polls.append((s, G.lock_holder()))
        if len(polls) == 3:
            G.HOLD.unlink()
    try:
        G.idle_gate = lambda **kw: True
        G.next_job = lambda failed, stages: None
        G.end_ready = lambda stages: True
        G.run_end = lambda: seen.append("end")
        G.do_job = lambda *a: seen.append("job")
        G.end_guard = lambda: (0, 0)
        G.disk_free_gb = lambda: 999
        G.stop_tunnel = lambda: None
        G.STOP = TMP / "no-such.STOP"
        G.hold_lock = lambda: real_hold(sleep=sleep)
        G.HOLD.write_text("waiting for Ollama back to 4 slots", encoding="utf-8")
        G.run(idle_exit_min=0)
        assert seen == ["end"] and len(polls) == 3 and all(s == G.HOLD_POLL_S for s, _ in polls)
        assert all(h and h["lane"] == G.LANE and h["pid"] == os.getpid() for _, h in polls)
        assert not G.HOLD.exists() and not G.LOCK.exists()       # released only after the hold went away
        log = G.LOG.read_text(encoding="utf-8")
        assert "HOLD: waiting for 4-slot restore" in log and "HOLD released" in log
        assert real_hold(sleep=lambda s: polls.append("x")) == 0 and polls[-1] != "x"   # no hold file: no wait
    finally:
        for k, v in saved.items():
            setattr(G, k, v)
        if G.HOLD.exists():
            G.HOLD.unlink()

def test_describe_slice_and_failures_only_inside_the_limit_slice():
    """60 ready modules, --limit 10 reaches only the first: only slice modules go to describe and are judged."""
    db = TMP / "slice.db"
    con = _course_db(db)
    iid = 100
    for mod in range(600, 660):
        for _ in range(3):
            iid += 1
            extra = json.dumps({"lesson": {"id": iid, "title": f"L{iid}", "module": {"id": mod}}})
            con.execute("INSERT INTO items (id, source_key, path, kind, extra) VALUES (?, 'curseduca:learning', ?, "
                        "'transcript', ?)", (iid, f"transcripts/s{iid}.txt", extra))
    con.execute("INSERT INTO describe (ref, dossier, model) VALUES ('item:101', '{}', 'qwen3:14b')")
    con.commit()
    con.close()
    mods = list(range(600, 660))
    assert G.describe_slice(mods, 10, db) == [600, 601, 602, 603]   # 2 + 3 + 3 + 2 undescribed
    saved = {k: getattr(G, k) for k in ("run_describe", "run_verify", "course_state", "describe_slice")}
    st = {m: 3 for m in mods}
    seen = []

    def describe_ok(m):
        seen.append(list(m))
        for x in m:
            st[x] = 0
        return 0
    try:
        G.describe_slice = lambda m, n: [x for x in m if st[x]][:4]
        G.run_describe = describe_ok
        G.run_verify = lambda m: {"verified": 1, "changed": []}
        G.course_state = lambda: {"mods": {m: {"undesc": n, "unemb": 0} for m, n in st.items()},
                                  "describe": [], "embed": []}
        failed = {}
        for _ in range(3):
            G.do_job("describe", [m for m in mods if st[m]], failed)
        assert seen[0] == [600, 601, 602, 603] and failed == {}  # modules outside the slice never counted
        G.run_describe = lambda m: 0                              # slice stuck: only slice modules counted
        G.do_job("describe", [m for m in mods if st[m]], failed)
        G.do_job("describe", [m for m in mods if st[m]], failed)
        assert set(failed) == {("describe", m) for m in (612, 613, 614, 615)} and set(failed.values()) == {2}
    finally:
        for k, v in saved.items():
            setattr(G, k, v)


def test_verify_ctx_groups_fit_and_oversize_fails_loudly():
    import types
    calls = []

    def orig_groups(blocks, size=99999):
        out, cur, n = [], [], 0
        for fid, b in blocks:
            if cur and n + len(b) > size:
                out.append(cur)
                cur, n = [], 0
            cur.append((fid, b))
            n += len(b)
        return out + ([cur] if cur else [])
    VF = types.SimpleNamespace(groups=orig_groups, SYSTEM="s" * 1350, SCHEMA={}, KEEP_ALIVE="30m")
    G.small_ctx(VF)
    G.small_ctx(VF)                                   # idempotent: wraps the original once
    blocks = [(f"F{i}", "x" * 1500) for i in range(9)]
    gs = VF.groups(blocks)
    assert all(sum(len(b) for _, b in g) <= G.VERIFY_CHARS for g in gs) and sum(len(g) for g in gs) == 9
    for g in gs:                                     # every capped group passes the 25 % margin
        user = "Aula: T\n\n" + "\n".join(b for _, b in g) + "\n\nDevolva o JSON com um item por id."
        assert G.ctx_estimate(VF.SYSTEM, user, len(g)) * 1.25 <= G.VERIFY_CTX

    def fake(model, system, user, schema, **kw):
        calls.append(kw)
        return {"checks": []}, {"prompt_eval_count": 3000, "eval_count": 500, "load_duration": 2e9}
    assert G.ask_ctx(VF, "T", gs[0], "qwen3:32b", chat_json=fake) == {"checks": []}
    assert calls[0]["num_ctx"] == G.VERIFY_CTX and calls[0]["num_predict"] == G.VERIFY_PREDICT
    slow = []
    fb = lambda title, group, model: (slow.append(len(group)), {"checks": ["slow"]})[1]  # noqa: E731
    # one huge block: not sent at the small ctx, goes to the 12288 fallback instead (never truncated)
    assert G.ask_ctx(VF, "T", [("F0", "y" * 30000)], "qwen3:32b", chat_json=fake, fallback=fb) == {"checks": ["slow"]}
    assert len(calls) == 1 and slow == [1] and G.CTX_STATS["over"] >= 1

    def full(model, system, user, schema, **kw):
        return {"checks": []}, {"prompt_eval_count": 5000, "eval_count": G.VERIFY_PREDICT}
    # answer hit the output cap: discarded, redone by the fallback
    assert G.ask_ctx(VF, "T", gs[0], "qwen3:32b", chat_json=full, fallback=fb) == {"checks": ["slow"]}
    assert slow == [1, len(gs[0])] and G.CTX_STATS["full"] >= 1


def test_run_holds_end_chain_while_undescribed_and_exits_nonzero():
    names = ["idle_gate", "next_job", "end_ready", "run_end", "disk_free_gb", "stop_tunnel", "STOP", "course_state"]
    saved = {k: getattr(G, k) for k in names}
    seen = []
    try:
        G.idle_gate = lambda **kw: True
        G.next_job = lambda failed, stages: None                   # queue empty because jobs are stuck
        G.end_ready = lambda stages: True
        G.run_end = lambda: seen.append("end")
        G.course_state = lambda: {"mods": {500: {"undesc": 3, "unemb": 0}}, "describe": [500], "embed": []}
        G.disk_free_gb = lambda: 999
        G.stop_tunnel = lambda: None
        G.STOP = TMP / "no-such.STOP"
        assert G.run(idle_exit_min=0) == 2 and seen == []
        assert "END held: 3 undescribed" in G.LOG.read_text(encoding="utf-8")
        G.course_state = lambda: {"mods": {500: {"undesc": 0, "unemb": 0}}, "describe": [], "embed": []}
        G.run(idle_exit_min=0)
        assert seen == ["end"]
    finally:
        for k, v in saved.items():
            setattr(G, k, v)


def test_two_pass_verify_defers_only_over_ctx_facts_to_one_12288_pass():
    """2 facts whose +-60 s window holds a giant diarized line (over 4096) + 2 normal ones: pass 1 asks the normal
    ones at 4096 (one answered supported, one left without a verdict); pass 2 asks exactly the 2 deferred facts at
    12288, back to back after every 4096 call; the normal facts are never asked again and keep their verdicts."""
    import re
    import verify_facts as VF
    saved = {k: getattr(VF, k) for k in ("LOG", "DROPPED", "groups")}
    VF.LOG, VF.DROPPED = TMP / "verify-run.log", TMP / "verify-dropped.jsonl"
    db = TMP / "twopass.db"
    con = _course_db(db)
    extra = json.dumps({"lesson": {"id": 2800, "title": "Aula longa", "module": {"id": 1008}}})
    con.execute("INSERT INTO items (id, source_key, path, kind, extra) VALUES (497, 'curseduca:learning', "
                "'transcripts/y.txt', 'transcript', ?)", (extra,))
    giant = "[05:00] [SPEAKER_02] " + " ".join(f"palavra{i:05d}" for i in range(1400))  # ~18k chars, one line
    text = "\n".join(["[00:10] o arrematante paga a comissao do leiloeiro", "[00:20] o edital traz a matricula",
                      giant, "[05:30] fim da fala"])
    con.execute("INSERT INTO content (ref, text, lang, ocr) VALUES ('item:497', ?, 'pt', 0)", (text,))
    facts = [{"text": "normal-A", "quote": "paga a comissao do leiloeiro", "t": "00:10"},
             {"text": "normal-B", "quote": "o edital traz a matricula", "t": "00:20"},
             {"text": "over-1", "quote": "palavra00001 palavra00002 palavra00003", "t": "05:00"},
             {"text": "over-2", "quote": "palavra00010 palavra00011 palavra00012", "t": "05:10"}]
    con.execute("INSERT INTO describe (ref, dossier, model) VALUES ('item:497', ?, 'qwen3:14b')",
                (json.dumps({"concepts": facts}),))
    con.commit()
    calls = []
    verdict = {"normal-A": "supported", "over-1": "supported", "over-2": "not_stated"}  # normal-B: no verdict

    def fake(model, system, user, schema, **kw):
        names = re.findall(r"^fato: (.+)$", user, re.M)
        ids = re.findall(r"^### id: (F\d+)$", user, re.M)
        calls.append((kw["num_ctx"], model, names))
        checks = [{"id": i, "transcricao_diz": "x", "verdict": verdict[n], "reason": "r"}
                  for i, n in zip(ids, names) if n in verdict]
        return {"checks": checks}, {"prompt_eval_count": 1000, "eval_count": 100, "load_duration": 1e9}
    try:
        G.small_ctx(VF)
        st = G.two_pass_verify(VF, con, ["item:497"], chat_json=fake)
        ctxs = [c[0] for c in calls]
        assert ctxs == [G.VERIFY_CTX] * ctxs.count(G.VERIFY_CTX) + [12288, 12288], calls  # 4096 first, then pass 2
        assert sorted(n for c in calls if c[0] == 12288 for n in c[2]) == ["over-1", "over-2"]
        assert all(len(c[2]) == 1 for c in calls if c[0] == 12288)
        asked = [n for c in calls for n in c[2]]
        assert asked.count("normal-A") == 1 and asked.count("normal-B") == 1   # never re-asked in pass 2
        assert all(c[1] == G.CHECK_MODEL for c in calls)
        d = json.loads(con.execute("SELECT dossier FROM describe WHERE ref='item:497'").fetchone()[0])
        got = {f["text"]: f.get("check") for f in d["concepts"]}
        assert got == {"normal-A": "supported", "normal-B": "unverified", "over-1": "supported"}, got
        assert st["dropped"] == 1 and st["unverified"] == 1 and st["changed"] == ["item:497"], st
        assert G.PASS2_STATS["deferred"] == 2 and G.PASS2_STATS["calls"] == 2 and G.PASS2_STATS["answered"] == 2
    finally:
        for k, v in saved.items():
            setattr(VF, k, v)
        G.PASS2_STATS.update(deferred=0, lessons=0, calls=0, answered=0, load_s=0.0, secs=0.0)
        con.close()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} passed")
