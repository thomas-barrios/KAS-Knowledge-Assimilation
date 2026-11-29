"""check_corpus.py on a temp copy of tests/fixtures/check_corpus plus a temp DB. Runs with pytest or `python <this file>`."""
import contextlib
import io
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import check_corpus as C  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "check_corpus"
TEXT = "[00:10 ?] Início.\n[01:00 ?] O prazo é de 30 dias.\n[02:30 ?] Longe.\n"
DOSSIER = {"figures": [{"text": "Prazo de 30 dias.", "lesson": "Aula 100", "t": "01:00"}],
           "risks": [{"text": "Risco longe.", "lesson": "Aula 100", "t": "02:30"}]}


@contextlib.contextmanager
def corpus():
    """Temp corpus (fixture copy + one fake mp4 for lesson 100) and a kas.db with lesson 100 registered+described."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        root = Path(d) / "corpus"
        shutil.copytree(FIX, root)
        (root / "media" / "videos").mkdir(parents=True)
        (root / "media" / "videos" / "100.mp4").write_bytes(b"x")
        db = root / "kas.db"
        con = sqlite3.connect(db)
        con.executescript("CREATE TABLE items (id INTEGER PRIMARY KEY, kind TEXT, extra TEXT);"
                          "CREATE VIRTUAL TABLE content USING fts5(ref, text, lang UNINDEXED, ocr UNINDEXED);"
                          "CREATE TABLE describe (ref TEXT PRIMARY KEY, dossier TEXT);"
                          "CREATE TABLE embed (ref TEXT, chunk INTEGER, model TEXT, dim INTEGER, vec BLOB, text TEXT);")
        con.execute("INSERT INTO items VALUES (1, 'transcript', ?)", (json.dumps({"lesson": {"id": 100}}),))
        con.execute("INSERT INTO content VALUES ('item:1', ?, 'pt', 0)", (TEXT,))
        con.execute("INSERT INTO describe VALUES ('item:1', ?)", (json.dumps(DOSSIER),))
        con.execute("INSERT INTO embed VALUES ('facts:item:1', 0, 'bge-m3', 1, x'00', 't')")
        con.commit()
        con.close()
        yield root, db


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.main(list(argv))
    return code, out.getvalue()


def test_counts_per_stage():
    with corpus() as (root, db):
        con = C.connect_ro(db)
        table = dict(C.counts(root, con))
        con.close()
        assert table["s1"] == {"tree": 3, "video": 2, "lesson_json": 2, "mp4": 1, "manifest": 1, "transcript": 1,
                               "registered": 1, "md": 1, "described": 1, "embedded": 1}
        assert table["TOTAL"] == table["s1"]
        code, out = run("--corpus", str(root), "--db", str(db), "counts")
        lines = out.splitlines()
        assert code == 0 and lines[0].split() == ["slug"] + C.STAGES
        assert lines[1].split() == ["s1", "3", "2", "2", "1", "1", "1", "1", "1", "1", "1"]
        assert lines[2].split()[0] == "TOTAL"


def test_strict_exits_1_while_short_and_0_when_complete():
    with corpus() as (root, db):
        code, out = run("--corpus", str(root), "--db", str(db), "counts", "--strict")
        assert code == 1 and "SHORT s1 mp4 1 < video 2" in out
        # complete lesson 101 at every stage
        (root / "media" / "videos" / "101.mp4").write_bytes(b"x")
        with open(root / "media" / "manifest.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"status": "dup", "sha256": "bbbbbbbbbbbbbbbbff", "lesson": {"id": 101}}) + "\n")
        (root / "media" / "transcripts" / "bbbbbbbbbbbbbbbb.json").write_text("{}", encoding="utf-8")
        (root / "lessons" / "s1" / "10" / "101.md").write_text("# 101", encoding="utf-8")
        con = sqlite3.connect(db)
        con.execute("INSERT INTO items VALUES (2, 'transcript', ?)", (json.dumps({"lesson": {"id": 101}}),))
        con.execute("INSERT INTO describe VALUES ('item:2', '{}')")
        con.execute("INSERT INTO embed VALUES ('item:2', 0, 'bge-m3', 1, x'00', 't')")
        con.commit()
        con.close()
        code, out = run("--corpus", str(root), "--db", str(db), "counts", "--strict")
        assert code == 0 and "short=0" in out, out


def test_db_opened_read_only():
    with corpus() as (root, db):
        con = C.connect_ro(db)
        try:
            con.execute("INSERT INTO describe VALUES ('x', '{}')")
            raise AssertionError("write succeeded on a read-only connection")
        except sqlite3.OperationalError as e:
            assert "readonly" in str(e)
        missing = root / "nope.db"
        try:
            C.connect_ro(missing)
            raise AssertionError("missing DB opened")
        except sqlite3.OperationalError:
            pass
        con.close()
        assert not missing.exists()
    src = Path(C.__file__).read_text(encoding="utf-8")
    assert '?mode=ro", uri=True' in src


def test_cite_window_and_seed():
    with corpus() as (root, db):
        con = C.connect_ro(db)
        a, total = C.cite(con, 10, 1)
        b, _ = C.cite(con, 10, 1)
        con.close()
        assert total == 2 and len(a) == 2 and [x[3] for x in a] == [x[3] for x in b]
        by = {x[3]["text"]: x[4] for x in a}
        assert by["Prazo de 30 dias."] == ["[00:10] Início.", "[01:00] O prazo é de 30 dias."]
        assert by["Risco longe."] == ["[02:30] Longe."]
        code, out = run("--corpus", str(root), "--db", str(db), "cite", "--n", "1", "--seed", "1")
        assert code == 0 and "cited=1 of 2 facts" in out and " @0" in out and "  FACT: " in out


def test_window_bounds():
    assert C.window(TEXT, 70) == ["[00:10] Início.", "[01:00] O prazo é de 30 dias."]
    assert C.window(TEXT, 110) == ["[01:00] O prazo é de 30 dias.", "[02:30] Longe."]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok {t.__name__}")
    print(f"{len(tests)} passed")
