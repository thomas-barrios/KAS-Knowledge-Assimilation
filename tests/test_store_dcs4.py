"""python tests/test_store_dcs4.py"""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import store_dcs4 as s  # noqa: E402


def t_verify():
    n5 = {"1.mp4": {"size": "3", "sha256": "aa"}, "2.mp4": {"size": "3", "sha256": "bb"}, "3.mp4": {"size": "1", "sha256": "c"}}
    d4 = {"1.mp4": {"size": "3", "sha256": "aa"}, "2.mp4": {"size": "3", "sha256": "XX"}}
    r = {x["name"]: x["match"] for x in s.verify(n5, d4)}
    assert r == {"1.mp4": "True", "2.mp4": "False", "3.mp4": "False"}, r


def t_hash_reuses_manifest_only_on_size_match():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "7.mp4").write_bytes(b"abc")
        (d / "8.mp4").write_bytes(b"xyz")
        m = d / "m.jsonl"
        m.write_text(json.dumps({"lesson": {"id": 7}, "status": "ok", "size": 3, "sha256": "fromman"}) + "\n"
                     + json.dumps({"lesson": {"id": 8}, "status": "ok", "size": 99, "sha256": "wrong"}) + "\n")
        out = d / "o.csv"
        s.cmd_hash(SimpleNamespace(dir=str(d), out=str(out), known=str(m)))
        r = s.read_csv(out)
        assert r["7.mp4"]["sha256"] == "fromman" and r["7.mp4"]["src"] == "manifest"
        assert r["8.mp4"]["sha256"] == s.sha256(d / "8.mp4") and r["8.mp4"]["src"] == "hashed"
        s.cmd_hash(SimpleNamespace(dir=str(d), out=str(out), known=str(m)))  # resume: no duplicate rows
        assert len(out.read_text().splitlines()) == 3


def t_merge_skips_present_and_rewrites():
    src = [json.dumps({"member": "raw/curseduca/a/1/5/lesson.json", "status": "ok",
                       "lesson": {"id": 5, "json": r"C:\KAS-Corpus\work\x\lesson.json"}}),
           json.dumps({"member": "m", "status": "ok", "lesson": {"id": 6, "json": "j"}}),
           json.dumps({"member": "m", "status": "error", "lesson": {"id": 9, "json": "j"}}), "garbage"]
    out = s.merge(src, {6})
    assert [r["lesson"]["id"] for r in out] == [5]
    assert out[0]["lesson"]["json"] == r"C:\KAS-Corpus\learning\raw\curseduca\a\1\5\lesson.json", out[0]


def t_delete_only_verified():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        v = d / "videos"
        v.mkdir()
        (v / "1.mp4").write_bytes(b"abc")
        (v / "2.mp4").write_bytes(b"abc")
        (v / "3.mp4").write_bytes(b"abcd")  # size changed since verify
        (v / "keep.txt").write_bytes(b"x")
        csvp = d / "v.csv"
        csvp.write_text("name,size_note5,size_dcs4,sha_note5,sha_dcs4,match\n"
                        "1.mp4,3,3,aa,aa,True\n2.mp4,3,3,aa,bb,False\n3.mp4,3,3,aa,aa,True\n")
        log = d / "del.log"
        s.cmd_delete(SimpleNamespace(verify=str(csvp), dir=str(v), log=str(log)))
        assert sorted(p.name for p in v.iterdir()) == ["2.mp4", "3.mp4", "keep.txt"]
        assert len(log.read_text().splitlines()) == 1 and "1.mp4" in log.read_text()


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("t_")]
    for t in tests:
        t()
    print(f"{len(tests)} passed")
