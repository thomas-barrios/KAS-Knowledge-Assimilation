"""Refresh Heartbeat cells in SUPERVISOR-STATUS.md from evidence. Prints what it set."""
import os, re, datetime, pathlib
REPO = pathlib.Path(r"D:\Projects\KAS-Knowledge-Assimilation")
BOARD = REPO / ".planning/prompts/SUPERVISOR-STATUS.md"
HB = pathlib.Path.home() / ".claude/state/heartbeat"
QLOG = pathlib.Path(r"C:\KAS-Corpus\learning\gpu-queue.out.log")

def mt(p):
    return datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%H:%M") if p.exists() else None

beats = {}
q = [mt(QLOG), mt(QLOG.with_name("gpu-queue.log"))]
q = [x for x in q if x]
if q:
    beats["gpu-Gaia"] = max(q)
if HB.exists():
    for f in HB.glob("KAS-*.txt"):
        line = f.read_text(encoding="utf-8").strip().splitlines()
        m = re.match(r"\d{4}-\d\d-\d\d (\d\d:\d\d)", line[0]) if line else None
        beats[f.stem[4:]] = m.group(1) if m else mt(f)
now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
beats["supervisor-Sofia"] = now[-5:]

s = BOARD.read_text(encoding="utf-8")
L = s.split("\n")
L[0] = re.sub(r"updated \d{4}-\d\d-\d\d \d\d:\d\d", "updated " + now, L[0])
for i, row in enumerate(L):
    if not row.startswith("| "):
        continue
    cells = row.split(" | ")
    lane = cells[0][2:].strip()
    if lane in beats and len(cells) > 5 and re.fullmatch(r"\d\d:\d\d|—", cells[4].strip()):
        cells[4] = beats[lane]
        L[i] = " | ".join(cells)
BOARD.write_text("\n".join(L), encoding="utf-8")
print(now, beats)
