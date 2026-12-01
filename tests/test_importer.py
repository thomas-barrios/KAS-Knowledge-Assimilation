"""importer.py via `kas.py --project T --corpus-root <tmp> import` (step 7 plan 02). Synthetic inputs in a temp folder,
the real CLI in a subprocess (so config.py points at the temp project, never at a live corpus)."""
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KAS = ROOT / "kas" / "kas.py"
TMP = Path(tempfile.mkdtemp(prefix="kas-imp-"))
HAS_PDFTOTEXT = shutil.which("pdftotext") is not None


def cli(root, *args):
    p = subprocess.run([sys.executable, str(KAS), "--project", "T", "--corpus-root", str(root)] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


def counts(out):
    return {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", out.strip().splitlines()[-1])}


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)


def _pdf(path, text):
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            None, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    stream = f"BT /F1 18 Tf 10 50 Td ({text}) Tj ET"
    objs[3] = f"<</Length {len(stream)}>>stream\n{stream}\nendstream"
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj{o}endobj\n".encode()
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{x}\n%%EOF\n".encode()
    path.write_bytes(out)


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _mail(i, att=None):
    m = EmailMessage()
    m["From"] = f"Ana {i} <ana{i}@example.com>"
    m["To"] = "bob@example.org, Cid <cid@example.net>"
    m["Date"] = f"Mon, 0{i % 9 + 1} Dec 2025 10:00:00 -0300"
    m["Subject"] = f"Assunto {i}"
    m["Message-ID"] = f"<m{i}@example.com>"
    m.set_content(f"Corpo da mensagem {i} sobre leilao.")
    for name, data in att or []:
        m.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return m


def make_inputs(src):
    """12 files (incl. 1 duplicate, 2 media) + 5 .eml (2 with attachments) + 1 .mbox with 3 messages = 20 inputs."""
    src.mkdir(parents=True)
    (src / "a.txt").write_text("texto simples de teste", encoding="utf-8")
    (src / "b.md").write_text("# titulo\nmarkdown de teste", encoding="utf-8")
    (src / "c.csv").write_text("col1,col2\n1,2\n", encoding="utf-8")
    (src / "j.json").write_text('{"k": "valor json"}', encoding="utf-8")
    (src / "k.html").write_text("<html><body>pagina html</body></html>", encoding="utf-8")
    (src / "sub").mkdir()
    (src / "sub" / "a-copy.txt").write_text("texto simples de teste", encoding="utf-8")   # dup of a.txt
    _zip(src / "d.docx", {"word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>texto docx</w:t>'
                                               f'</w:r></w:p></w:body></w:document>'})
    _zip(src / "e.xlsx", {"xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><t>celula xlsx</t></si></sst>',
                          "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"/>'})
    _zip(src / "f.pptx", {"ppt/slides/slide1.xml": f'<p:sld xmlns:p="x" xmlns:a="{A}"><a:t>slide pptx</a:t></p:sld>'})
    _pdf(src / "g.pdf", "texto do pdf")
    (src / "h.mp3").write_bytes(b"ID3" + b"\x00" * 200)
    (src / "i.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200)
    (src / "noise.exe").write_bytes(b"MZ")                                                  # skipped, not an input
    mail = src / "mail"
    mail.mkdir()
    for i in range(5):
        att = [(f"anexo{i}.bin", f"anexo binario {i}".encode())] if i < 2 else None
        (mail / f"m{i}.eml").write_bytes(bytes(_mail(i, att)))
    import mailbox
    mb = mailbox.mbox(str(mail / "box.mbox"))
    for i in range(5, 8):
        mb.add(_mail(i))
    mb.flush()
    mb.close()


def db(root):
    con = sqlite3.connect(root / "T" / "kas.db")
    con.row_factory = sqlite3.Row
    return con


def test_import_counts_text_mail_attachments_and_reruns():
    root, src = TMP / "r1", TMP / "src1"
    make_inputs(src)
    cli(root, "init")
    c = counts(cli(root, "import", str(src)))
    assert c["inputs"] == 20 and c["new"] == 20 and c["changed"] == 0 and c["same"] == 0 and c["dup"] == 1, c
    assert c["attachments"] == 2 and c["pdf_no_text"] == (0 if HAS_PDFTOTEXT else 1)
    con = db(root)
    text = dict(con.execute("SELECT i.ext, c.text FROM items i JOIN content c ON c.ref='item:'||i.id "
                            "WHERE i.source_key='files:src1'").fetchall())
    for ext in ("txt", "md", "csv", "json", "html", "docx", "xlsx", "pptx"):
        assert text.get(ext), ext
    assert "texto docx" in text["docx"] and "celula xlsx" in text["xlsx"] and "slide pptx" in text["pptx"]
    if HAS_PDFTOTEXT:
        assert "texto do pdf" in text["pdf"]
    media = con.execute("SELECT name FROM items WHERE kind='media' ORDER BY name").fetchall()
    assert [r[0] for r in media] == ["h.mp3", "i.mp4"]
    assert not con.execute("SELECT 1 FROM content c JOIN items i ON c.ref='item:'||i.id WHERE i.kind='media'").fetchone()
    assert con.execute("SELECT count(*) FROM items WHERE dup_of IS NOT NULL AND source_key='files:src1'").fetchone()[0] == 1
    msgs = con.execute("SELECT * FROM messages").fetchall()
    assert len(msgs) == 8 and all(m["sender"] and m["to_addrs"] and m["date"] and m["subject"] for m in msgs)
    bodies = [r[0] for r in con.execute("SELECT text FROM content WHERE ref LIKE 'msg:%'")]
    assert len(bodies) == 8 and all("Corpo da mensagem" in b for b in bodies)
    atts = con.execute("SELECT extra FROM items WHERE source_key='mail:src1'").fetchall()
    assert len(atts) == 2 and all(json.loads(a[0])["msg"] for a in atts)
    assert con.execute("SELECT count(*) FROM attachments").fetchone()[0] == 2
    blobs = con.execute("SELECT count(*) FROM blobs").fetchone()[0]
    assert blobs == 13                                    # 11 unique files + 2 attachments; the dup is stored once
    assert sum(1 for p in (root / "T" / "repo").rglob("*") if p.is_file()) == blobs
    con.execute("UPDATE items SET status='done'")         # as if describe/embed had taken them
    con.execute("UPDATE messages SET status='done'")
    con.commit()
    con.close()

    c = counts(cli(root, "import", str(src)))             # same inputs again: untouched
    assert (c["new"], c["changed"], c["same"], c["dup"]) == (0, 0, 20, 1), c
    for i in range(5):
        (src / f"new{i}.txt").write_text(f"arquivo novo {i}", encoding="utf-8")
    c = counts(cli(root, "import", str(src)))
    assert (c["new"], c["changed"], c["same"], c["dup"]) == (5, 0, 20, 1), c
    con = db(root)
    fetched = [r[0] for r in con.execute("SELECT name FROM items WHERE status='fetched' ORDER BY name")]
    assert fetched == [f"new{i}.txt" for i in range(5)]
    assert not con.execute("SELECT 1 FROM messages WHERE status='fetched'").fetchone()
    con.close()


def test_changed_file_is_redone():
    root, src = TMP / "r2", TMP / "src2"
    src.mkdir()
    (src / "x.txt").write_text("um", encoding="utf-8")
    cli(root, "init")
    cli(root, "import", str(src))
    (src / "x.txt").write_text("dois", encoding="utf-8")
    c = counts(cli(root, "import", str(src)))
    assert (c["new"], c["changed"], c["same"]) == (0, 1, 0), c
    con = db(root)
    assert con.execute("SELECT text FROM content WHERE ref LIKE 'item:%'").fetchone()[0] == "dois"
    con.close()


def test_attachment_equal_to_a_file_is_a_dup_not_a_new_copy():
    root, src = TMP / "r3", TMP / "src3"
    src.mkdir()
    (src / "doc.txt").write_bytes(b"mesmo conteudo")
    (src / "m.eml").write_bytes(bytes(_mail(1, [("doc-anexo.txt", b"mesmo conteudo")])))
    cli(root, "init")
    c = counts(cli(root, "import", str(src)))
    assert c["att_dup"] == 1 and c["attachments"] == 1, c
    con = db(root)
    a = con.execute("SELECT dup_of FROM items WHERE source_key='mail:src3'").fetchone()[0]
    f = con.execute("SELECT id FROM items WHERE source_key='files:src3'").fetchone()[0]
    assert a == f and con.execute("SELECT count(*) FROM blobs").fetchone()[0] == 1
    con.close()


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
