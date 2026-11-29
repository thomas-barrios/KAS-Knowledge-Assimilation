import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import describe_course as D  # noqa: E402

TEXT = "[00:08 ?] Olá, bem-vindo.\n[01:15 ?] A desocupação começa com a notificação.\nsem carimbo\n[12:03 SPEAKER_00] Fim."


def test_clean_lines_and_last_stamp():
    lines = D.clean_lines(TEXT)
    assert lines[0] == (8, "[00:08] Olá, bem-vindo.")
    assert lines[2] == (75, "sem carimbo")
    assert D.last_stamp(TEXT) == 723


def test_parts_split_on_line_boundaries():
    lines = D.clean_lines(TEXT)
    ps = D.parts(lines, size=40)
    assert sum(len(p) for p in ps) == len(lines)
    assert all(len(p) >= 1 for p in ps)


def test_label_part_snaps_and_drops(monkeypatch):
    out = {"summary": "s", "key_points": [], "facts": {c: [] for c in D.CATEGORIES}}
    q = "A desocupação começa com a notificação"
    out["facts"]["procedures"] = [{"text": "a", "t": "01:20", "quote": q}, {"text": "b", "t": "99:00", "quote": q},
                                  {"text": "c", "t": "x", "quote": q}]
    monkeypatch.setattr(D, "chat_json", lambda *a, **k: (out, {}))
    _, facts, bad, _ = D.label_part("Aula", D.clean_lines(TEXT), "m")
    assert facts["procedures"] == [{"text": "a", "lesson": "Aula", "t": "01:15", "quote": q}]
    assert bad == {"t": 2, "quote": 0}


LONG = ("[00:10 ?] Primeiro entre no imóvel vazio com uma testemunha.\n"
        "[00:40 ?] Depois o advogado pede a imissão na posse.\n"
        "[03:00 ?] Verifique a matrícula do imóvel no cartório.")


def test_quote_drop_rule(monkeypatch):
    out = {"summary": "s", "key_points": [], "facts": {c: [] for c in D.CATEGORIES}}
    out["facts"]["checklists"] = [
        {"text": "kept: folded match, t drifted 30 s", "t": "01:10", "quote": "o ADVOGADO pede a imissao na posse"},
        {"text": "invented: not in transcript", "t": "00:40", "quote": "verificar no edital se o imóvel está desocupado"},
        {"text": "too far: quote said at 03:00, t = 00:10", "t": "00:10", "quote": "verifique a matrícula do imóvel"},
        {"text": "too short quote", "t": "00:10", "quote": "imóvel vazio"},
    ]
    monkeypatch.setattr(D, "chat_json", lambda *a, **k: (out, {}))
    _, facts, bad, _ = D.label_part("Aula", D.clean_lines(LONG), "m")
    assert [f["text"] for f in facts["checklists"]] == ["kept: folded match, t drifted 30 s"]
    assert facts["checklists"][0]["t"] == "00:40"  # t moved to the line that holds the quote
    assert bad == {"t": 0, "quote": 3}


def test_quote_spanning_two_lines():
    part = D.clean_lines(LONG)
    assert D.quote_stamp(part, 20, "com uma testemunha Depois o advogado") == 10


def test_secs_mmss():
    assert D.secs("[03:07") == 187 and D.secs("03:07") == 187 and D.secs("") is None
    assert D.mmss(187) == "03:07"


def test_all_covers_every_module(tmp_path=None):
    import json
    import subprocess
    import tempfile
    import sqlite3
    db = Path(tmp_path or tempfile.mkdtemp()) / "t.db"
    sqlite3.connect(db).execute("CREATE TABLE attachments (msg_id INTEGER, name TEXT, sha256 TEXT)").connection.close()
    con = D.connect(str(db))
    for iid, mod in ((1, 362), (2, 371), (3, 999)):
        lesson = {"lesson": {"title": f"aula {iid}", "module": {"id": mod}}}
        con.execute("INSERT INTO items (id, source_key, path, kind, extra) VALUES (?, 'curseduca', ?, 'transcript', ?)",
                    (iid, f"p{iid}", json.dumps(lesson)))
        con.execute("INSERT INTO content (ref, text) VALUES (?, '[00:01 ?] x')", (f"item:{iid}",))
    con.commit()
    assert [m for _, _, m, _ in D.lessons(con)] == [362, 371]          # default unchanged
    assert [m for _, _, m, _ in D.lessons(con, None)] == [362, 371, 999]
    con.close()
    script = Path(__file__).resolve().parents[1] / "kas" / "describe_course.py"
    out = subprocess.run([sys.executable, str(script), "--db", str(db), "--stats", "--all"], capture_output=True, text=True,
                         encoding="utf-8").stdout
    assert out.strip().splitlines()[-1] == "lessons_described=0 of 3"
    out = subprocess.run([sys.executable, str(script), "--db", str(db), "--stats"], capture_output=True, text=True,
                         encoding="utf-8").stdout
    assert out.strip().splitlines()[-1] == "lessons_described=0 of 2"


def test_retry_when_too_few_facts(monkeypatch):
    calls = []

    def fake(title, text, model):
        calls.append(1)
        n = 0 if len(calls) == 1 else 4
        return "s", [], {"concepts": [{"text": f"f{i}", "lesson": title, "t": "00:01"} for i in range(n)]}, {"t": 0, "quote": 0}
    monkeypatch.setattr(D, "label_lesson", fake)
    _, _, _, merged, _, _ = D.describe_lesson("item:1", "Aula", "[00:01] x", "m")
    assert len(calls) == 2 and len(merged["concepts"]) == 4
    calls.clear()
    monkeypatch.setattr(D, "label_lesson", lambda *a: (calls.append(1), ("s", [], {"concepts": [{}] * 5}, {}))[1])
    D.describe_lesson("item:1", "Aula", "x", "m")
    assert len(calls) == 1  # enough facts: no second call
