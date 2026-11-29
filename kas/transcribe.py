"""Transcribe the Opus files from takeout_audio.py with faster-whisper large-v3 (R9 T4-T5).

Audio is decoded by ffmpeg (no PyAV: av 19 breaks faster-whisper 1.2.1 on Python 3.14).
Run with D:\\Projects\\data\\venv-whisper\\Scripts\\python.exe.
"""
import argparse, glob, json, os, subprocess, sys, time
from pathlib import Path

VENV = Path(r"D:\Projects\data\venv-whisper")
os.environ["PATH"] = ";".join(glob.glob(str(VENV / "Lib/site-packages/nvidia/*/bin"))) + ";" + os.environ["PATH"]

import numpy as np  # noqa: E402
from faster_whisper import BatchedInferencePipeline, WhisperModel  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MEDIA as OUT  # noqa: E402
SR = 16000


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(OUT / "transcribe.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def decode(path):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                        "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(b, np.float32)


def repeat_flags(segs, n=3):
    """Mark runs of >= n identical consecutive texts (Whisper loop / silence hallucination)."""
    run = 1
    for i in range(1, len(segs)):
        run = run + 1 if segs[i]["text"] == segs[i - 1]["text"] else 1
        if run >= n:
            for j in range(i - run + 1, i + 1):
                segs[j]["repeat"] = True
    return sum(1 for s in segs if s.get("repeat"))


def queue(only):
    rows, seen = [], set()
    m = OUT / "manifest.jsonl"
    for line in m.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("status") != "ok" or r["audio"] in seen:
            continue
        if only and r["audio"] not in only and r["sha256"][:16] not in only:
            continue
        seen.add(r["audio"])
        rows.append(r)
    return rows


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", nargs="*", default=[], help="audio file names or sha16 prefixes")
    ap.add_argument("--file", type=Path, help="transcribe one audio file (test), print text")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    OUT = a.out
    (OUT / "transcripts").mkdir(parents=True, exist_ok=True)

    model = WhisperModel(a.model, device="cuda", compute_type="int8_float16")
    pipe = BatchedInferencePipeline(model)

    def run_one(path):
        t0 = time.time()
        audio = decode(path)
        dur = len(audio) / SR
        # language detected, not forced: forcing "pt" translated English meetings into Portuguese (bench 2026-11-27)
        segs_iter, info = pipe.transcribe(audio, language=None, multilingual=True, batch_size=a.batch,
                                          vad_filter=True, beam_size=5, temperature=0.0, word_timestamps=True)
        run_one.lang = (info.language, round(info.language_probability, 2))
        segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                 "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3),
                 "words": [[round(w.start, 2), round(w.end, 2), w.word] for w in (s.words or [])]}
                for s in segs_iter]
        el = time.time() - t0
        return segs, dur, el

    if a.file:
        segs, dur, el = run_one(a.file)
        print(f"{dur:.0f}s audio in {el:.1f}s = {dur / max(el, 1e-6):.1f}x real time")
        for s in segs:
            print(f"[{s['start']:7.1f}] {s['text']}")
        return

    rows = queue(set(a.only))
    todo = [r for r in rows if not (OUT / "transcripts" / (Path(r["audio"]).stem + ".json")).exists()]
    if a.limit:
        todo = todo[:a.limit]
    log(f"START {len(todo)} of {len(rows)} files, model={a.model} batch={a.batch}")
    tot_dur = tot_el = 0
    for k, r in enumerate(todo, 1):
        src = OUT / "audio" / r["audio"]
        try:
            segs, dur, el = run_one(src)
        except Exception as e:
            log(f"FAIL {r['audio']} {r['name']}: {e!r}")
            continue
        reps = repeat_flags(segs)
        doc = {"audio": r["audio"], "sha256": r["sha256"], "name": r["name"], "member": r["member"],
               "duration_s": dur, "model": a.model, "language": run_one.lang[0],
               "language_probability": run_one.lang[1], "elapsed_s": round(el, 1),
               "repeat_segments": reps, "segments": segs}
        dst = OUT / "transcripts" / (Path(r["audio"]).stem + ".json")
        tmp = dst.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(tmp, dst)
        dst.with_suffix(".txt").write_text("\n".join(s["text"] for s in segs), encoding="utf-8")
        tot_dur, tot_el = tot_dur + dur, tot_el + el
        log(f"OK {k}/{len(todo)} {r['name'][:60]} {dur / 60:.1f} min in {el:.0f}s "
            f"({dur / max(el, 1e-6):.0f}x) segs={len(segs)} repeats={reps}")
    if tot_el:
        log(f"DONE {tot_dur / 3600:.2f} h audio in {tot_el / 3600:.2f} h = {tot_dur / tot_el:.0f}x")


if __name__ == "__main__":
    sys.exit(main())
