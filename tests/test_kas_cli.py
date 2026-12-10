"""kas.py --project entry (step 7 plan 01). Temp folders only; module runs are mocked."""
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import kas as K  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="kas-cli-"))
LIVE = "ROI-Investimentos\\Smart-Leiloes"


def _tables(db):
    con = sqlite3.connect(db)
    try:
        return {n for (n,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        con.close()


def test_init_creates_layout_schema_and_project_json_idempotent():
    root = TMP / "r1"
    assert K.main(["--project", "T1", "--corpus-root", str(root), "init"]) == 0
    c = root / "T1"
    assert all((c / f).is_dir() for f in ("raw", "media", "lessons", "repo"))
    pj = json.loads((c / "project.json").read_text(encoding="utf-8"))
    assert pj["name"] == "T1" and pj["created"] and pj["describe_prompt"] is None
    import db as DB
    want = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", DB.SCHEMA))
    got = _tables(c / "kas.db")
    assert want and want <= got                                   # every db.py table
    assert {"items", "describe", "embed", "attachments", "blobs"} <= got
    before = ((c / "project.json").read_text(encoding="utf-8"), sorted(got))
    assert K.main(["--project", "T1", "--corpus-root", str(root), "init"]) == 0   # second init: no change
    assert ((c / "project.json").read_text(encoding="utf-8"), sorted(_tables(c / "kas.db"))) == before


def test_status_of_new_corpus_prints_zero_counts(capsys):
    root = TMP / "r2"
    assert K.main(["--project", "T1", "--corpus-root", str(root), "init"]) == 0
    capsys.readouterr()
    assert K.main(["--project", "T1", "--corpus-root", str(root), "status"]) == 0
    assert capsys.readouterr().out.strip() == "items=0 described=0 embedded=0"


def test_every_module_command_runs_with_the_project_env_only():
    root = TMP / "r3"
    c = root / "T1"
    c.mkdir(parents=True)
    (c / "kas.db").write_bytes(b"")
    want = {"assimilate": ["assimilate.py"], "describe": ["describe_course.py"], "embed": ["embed.py"],
            "query": ["describe_course.py", "query"], "browse": ["browse.py"], "import": ["importer.py"]}
    assert set(want) == set(K.COMMANDS)
    for cmd, mod in want.items():
        seen = []

        def run(argv, env=None, cwd=None):
            seen.append((argv, env))
            return subprocess.CompletedProcess(argv, 0)
        assert K.main(["--project", "T1", "--corpus-root", str(root), cmd, "x", "--y"], run=run) == 0
        argv, env = seen[0]
        assert Path(argv[1]).name == mod[0] and argv[2:] == mod[1:] + ["x", "--y"]
        assert env["KAS_CORPUS"] == str(c) and env["KAS_DB"] == str(c / "kas.db") and env["INDEX_DB"] == env["KAS_DB"]
        assert LIVE not in json.dumps(argv) and not any(LIVE in str(v) for k, v in env.items() if k.startswith(("KAS", "INDEX")))


def test_module_command_without_init_exits_2():
    assert K.main(["--project", "Nope", "--corpus-root", str(TMP / "r4"), "embed"],
                  run=lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran"))) == 2


def test_bad_project_names_exit_2():
    for bad in ("", "a b", "../x", "x" * 41, "é", "a/b", "C:"):
        try:
            K.main(["--project", bad, "--corpus-root", str(TMP / "r5"), "status"])
            raise AssertionError(f"accepted {bad!r}")
        except SystemExit as e:
            assert e.code == 2
    assert not (TMP / "r5").exists()


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))


def test_corpus_found_flat_or_under_a_company():
    root = TMP / "r-company"
    assert K.main(["--project", "Flat", "--corpus-root", str(root), "init"]) == 0
    assert K.main(["--project", "Deep", "--company", "Acme", "--corpus-root", str(root), "init"]) == 0
    assert K.corpus("Flat", root) == root / "Flat"
    assert K.corpus("Deep", root) == root / "Acme" / "Deep"          # found without --company
    assert K.corpus("New", root) == root / "New"                      # a new project starts flat
    assert K.main(["--project", "Deep", "--corpus-root", str(root), "status"]) == 0
