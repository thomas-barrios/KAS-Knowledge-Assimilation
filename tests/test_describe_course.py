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
    out["facts"]["procedures"] = [{"text": "a", "t": "01:20"}, {"text": "b", "t": "99:00"}, {"text": "c", "t": "x"}]
    monkeypatch.setattr(D, "chat_json", lambda *a, **k: (out, {}))
    _, facts, bad, _ = D.label_part("Aula", D.clean_lines(TEXT), "m")
    assert facts["procedures"] == [{"text": "a", "lesson": "Aula", "t": "01:15"}]
    assert bad == 2


def test_secs_mmss():
    assert D.secs("[03:07") == 187 and D.secs("03:07") == 187 and D.secs("") is None
    assert D.mmss(187) == "03:07"
