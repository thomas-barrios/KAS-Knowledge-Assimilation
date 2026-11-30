"""Tests for kas/verify_facts.py (no model, no DCS4). Run: python tests/test_verify_facts.py"""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import verify_facts as V  # noqa: E402

TEXT = ("[00:10 ?] Bem-vindos ao módulo de desocupação.\n"
        "[00:19 ?] Não deixe de arrematar um imóvel porque ele está ocupado.\n"
        "[00:41 ?] Em 90% das vezes o imóvel ocupado é desocupado de forma amigável.\n"
        "[05:00 ?] Até a próxima aula.")


def fact(text, t, quote, **k):
    return {"text": text, "lesson": "11.1 - Introdução", "t": t, "quote": quote, **k}


def make_db(dossier):
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("CREATE TABLE items (id INTEGER PRIMARY KEY, kind TEXT, dup_of INTEGER, extra TEXT);"
                      "CREATE TABLE content (ref TEXT, text TEXT);"
                      "CREATE TABLE describe (ref TEXT PRIMARY KEY, dossier TEXT, model TEXT);")
    con.execute("INSERT INTO items VALUES (22, 'transcript', NULL, ?)",
                (json.dumps({"lesson": {"title": "11.1 - Introdução", "module": {"id": 371}}}),))
    con.execute("INSERT INTO content VALUES ('item:22', ?)", (TEXT,))
    con.execute("INSERT INTO describe VALUES ('item:22', ?, ?)", (json.dumps(dossier, ensure_ascii=False), V.MODEL))
    con.commit()
    return con


def base():
    return {"concepts": [], "legal_refs": [], "procedures": [], "examples": [], "risks": [],
            # model-path fixture: a quote without negation, so the negation guard leaves it to the model
            "checklists": [fact("verificar se o imóvel está ocupado antes de arrematar", "00:19",
                                "arrematar um imóvel porque ele está ocupado")],
            "figures": [fact("90% dos imóveis ocupados são desocupados de forma amigável", "00:41",
                             "90% das vezes o imóvel ocupado é desocupado de forma amigável"),
                        fact("o curso tem 12 módulos", "00:10", "bem-vindos ao módulo de desocupação")]}


def run(con, answer, **k):
    """answer: dict fid -> verdict, or a callable(title, group, model) returning the raw model output."""
    calls = []

    def chat(title, group, model):
        calls.append([fid for fid, _ in group])
        if callable(answer):
            return answer(title, group, model)
        return {"checks": [{"id": fid, "verdict": answer[fid], "reason": "r"} for fid, _ in group if fid in answer]}
    tmp = Path(tempfile.mkdtemp())
    s = V.verify_refs(con, ["item:22"], V.MODEL, 1, chat=chat, dropped_path=tmp / "dropped.jsonl",
                      log_path=tmp / "run.log", **k)
    dropped = [json.loads(l) for l in (tmp / "dropped.jsonl").read_text(encoding="utf-8").splitlines()] \
        if (tmp / "dropped.jsonl").exists() else []
    log = (tmp / "run.log").read_text(encoding="utf-8") if (tmp / "run.log").exists() else ""
    return s, dropped, log, calls


def facts(con):
    d = V.dossier(con, "item:22")
    return [f for c in V.D.CATEGORIES for f in d.get(c) or []]


def test_drop_contradicted_and_not_stated_keep_supported():
    con = make_db(base())
    # fids follow CATEGORIES order: concepts, legal_refs, procedures, checklists (F0), figures (F1, F2), ...
    s, dropped, _, _ = run(con, {"F0": "contradicted", "F1": "supported", "F2": "not_stated"})
    assert (s["verified"], s["kept"], s["dropped"], s["unverified"]) == (3, 1, 2, 0), s
    assert s["changed"] == ["item:22"]
    left = facts(con)
    assert [f["text"] for f in left] == ["90% dos imóveis ocupados são desocupados de forma amigável"]
    assert left[0]["check"] == "supported"
    assert sorted(x["verdict"] for x in dropped) == ["contradicted", "not_stated"]
    bad = [x for x in dropped if x["verdict"] == "contradicted"][0]
    assert bad["ref"] == "item:22" and bad["fact"]["text"].startswith("verificar se o imóvel está ocupado")
    assert set(bad) >= {"ref", "fact", "verdict", "reason"}


def test_checker_model_differs_from_describe_model():
    con = make_db(base())
    calls = []

    def chat(title, group, model):
        calls.append(model)
        return {"checks": [{"id": f, "verdict": "contradicted" if f == "F0" else "supported", "reason": ""} for f, _ in group]}
    tmp = Path(tempfile.mkdtemp())
    s = V.verify_refs(con, ["item:22"], V.MODEL, 1, check_model="qwen3:32b", chat=chat, dropped_path=tmp / "d.jsonl", log_path=tmp / "l.log")
    assert calls == ["qwen3:32b"] and s["verified"] == 3 and s["dropped"] == 1
    assert len(facts(con)) == 2  # describe row of qwen3:14b updated in place
    assert json.loads((tmp / "d.jsonl").read_text(encoding="utf-8"))["model"] == "qwen3:32b"


def test_partial_is_dropped():
    con = make_db(base())
    s, dropped, _, _ = run(con, {"F0": "partial", "F1": "supported", "F2": "supported"})
    assert s["dropped"] == 1 and dropped[0]["verdict"] == "partial"
    assert len(facts(con)) == 2


def test_malformed_answer_keeps_facts_and_logs():
    con = make_db(base())

    def broken(title, group, model):
        raise json.JSONDecodeError("Expecting value", "", 0)
    s, dropped, log, _ = run(con, broken)
    assert (s["kept"], s["dropped"], s["unverified"]) == (3, 0, 3), s
    assert dropped == []
    assert all(f["check"] == "unverified" for f in facts(con))
    assert "MALFORMED item:22" in log and "UNVERIFIED item:22" in log


def test_missing_or_unknown_verdict_keeps_fact_unverified():
    con = make_db(base())
    s, dropped, log, _ = run(con, lambda t, g, m: {"checks": [{"id": "F0", "verdict": "contradicted", "reason": "x"},
                                                               {"id": "F1", "verdict": "maybe", "reason": "x"},
                                                               "garbage"]})
    assert (s["kept"], s["dropped"], s["unverified"]) == (2, 1, 2), s
    assert {f["text"]: f["check"] for f in facts(con)} == {
        "90% dos imóveis ocupados são desocupados de forma amigável": "unverified", "o curso tem 12 módulos": "unverified"}
    assert "no verdict for F1,F2" in log


def test_already_verified_skipped_unless_redo():
    con = make_db(base())
    run(con, {"F0": "supported", "F1": "supported", "F2": "supported"})
    s, _, _, calls = run(con, {})
    assert s["verified"] == 0 and calls == []
    s, dropped, _, calls = run(con, {"F0": "contradicted", "F1": "supported", "F2": "supported"}, redo=True)
    assert s["verified"] == 3 and s["dropped"] == 1 and len(calls) == 1
    assert len(facts(con)) == 2


def test_unverified_fact_is_retried():
    con = make_db(base())
    run(con, {"F0": "supported", "F1": "supported"})  # F2 unanswered -> unverified
    s, _, _, calls = run(con, {"F2": "not_stated"})
    assert calls == [["F2"]] and s["dropped"] == 1
    assert all(f["check"] == "supported" for f in facts(con))


ITEM22 = fact("verificar se o imóvel está ocupado antes de arrematar", "00:19",
              "não deixe de arrematar um imóvel porque ele está ocupado")
KEEPS_NEG = fact("Não entrar em contato com o ocupante antes de arrematar", "00:53",
                 "não entre em contato com o ocupante antes mesmo de arrematar")


def test_guard_drops_item22_inversion():
    d = base()
    d["checklists"] = [ITEM22]
    con = make_db(d)
    tmp = Path(tempfile.mkdtemp())
    g = V.guard_refs(con, ["item:22"], dropped_path=tmp / "d.jsonl", log_path=tmp / "l.log")
    assert (g["guarded"], g["dropped"], g["changed"]) == (3, 1, ["item:22"]), g
    assert ITEM22["text"] not in [f["text"] for f in facts(con)]
    x = json.loads((tmp / "d.jsonl").read_text(encoding="utf-8"))
    assert x["verdict"] == "negation_guard" and x["fact"]["t"] == "00:19" and "nao" in x["reason"]


def test_guard_keeps_fact_with_negation_and_untouched_without():
    d = base()
    d["risks"] = [KEEPS_NEG]
    con = make_db(d)
    before = facts(con)
    tmp = Path(tempfile.mkdtemp())
    g = V.guard_refs(con, ["item:22"], dropped_path=tmp / "d.jsonl", log_path=tmp / "l.log")
    assert g["dropped"] == 0 and g["changed"] == [] and facts(con) == before
    assert V.negation_guard(KEEPS_NEG) is None
    assert V.negation_guard(fact("x", "00:41", "90% das vezes o imóvel ocupado")) is None
    assert V.negation_guard(fact("evitar o contato", "00:53", "Nunca procure o ocupante")) is not None


def test_guard_runs_before_model_in_verify_refs():
    d = base()
    d["checklists"].append(ITEM22)
    con = make_db(d)
    seen = []

    def chat(title, group, model):
        seen.extend(b for _, b in group)
        return {"checks": [{"id": f, "verdict": "supported", "reason": ""} for f, _ in group]}
    tmp = Path(tempfile.mkdtemp())
    s = V.verify_refs(con, ["item:22"], V.MODEL, 1, chat=chat, dropped_path=tmp / "d.jsonl", log_path=tmp / "l.log")
    assert s["guarded"] == 1 and s["dropped"] == 1 and s["kept"] == 3 and s["changed"] == ["item:22"], s
    assert not any("não deixe de arrematar" in b for b in seen)  # never sent to the model


def test_guard_only_touches_no_ollama():
    d = base()
    d["checklists"] = [ITEM22]
    con = make_db(d)

    def boom(*a, **k):
        raise AssertionError("Ollama called")
    old = (V.common.ollama, V.common.chat_json, V.ask)
    V.common.ollama = V.common.chat_json = V.ask = boom
    try:
        tmp = Path(tempfile.mkdtemp())
        g = V.guard_refs(con, ["item:22"], dropped_path=tmp / "d.jsonl", log_path=tmp / "l.log")
    finally:
        V.common.ollama, V.common.chat_json, V.ask = old
    assert g["dropped"] == 1


def test_window_and_split():
    lines = V.D.clean_lines(TEXT)
    w = V.window(lines, "00:19")
    assert "[00:10]" in w and "[00:41]" in w and "[05:00]" not in w
    assert V.window(lines, "x") == ""
    gs = V.groups([("F0", "a" * 30), ("F1", "b" * 30), ("F2", "c" * 30)], size=70)
    assert [[f for f, _ in g] for g in gs] == [["F0", "F1"], ["F2"]]


def test_large_lesson_split_into_calls():
    d = base()
    d["examples"] = [fact(f"exemplo {i}", "00:41", "90% das vezes o imóvel ocupado") for i in range(40)]
    con = make_db(d)
    old = V.MAX_INPUT
    try:
        V.groups.__defaults__ = (2000,)
        s, _, _, calls = run(con, lambda t, g, m: {"checks": [{"id": f, "verdict": "supported", "reason": ""}
                                                              for f, _ in g]})
    finally:
        V.groups.__defaults__ = (old,)
    assert len(calls) > 1 and sum(len(c) for c in calls) == 43 and s["kept"] == 43


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for n, f in tests:
        try:
            f()
            print(f"PASS {n}")
        except Exception as e:
            failed += 1
            print(f"FAIL {n}: {type(e).__name__}: {e}")
    print(f"{len(tests) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
