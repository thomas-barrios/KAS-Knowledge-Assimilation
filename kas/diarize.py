"""Speaker labels for transcripts from transcribe.py (pyannote speaker-diarization-community-1).

Run with D:\\Projects\\data\\venv-diar\\Scripts\\python.exe (torch 2.11 cu130; kept apart from the
Whisper venv). Needs HF_TOKEN (user env) with access to pyannote/speaker-diarization-community-1
(agreed 2026-11-27). Audio goes in as a waveform, so torchcodec/FFmpeg DLLs are not used.
Adds "speaker" to each transcript segment (largest time overlap) and writes <stem>.diar.json.
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import MEDIA as OUT  # noqa: E402
SR = 16000


def token():
    t = os.environ.get("HF_TOKEN")
    if not t and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                t = winreg.QueryValueEx(k, "HF_TOKEN")[0]
        except OSError:
            t = None
    if not t:
        sys.exit("HF_TOKEN not set")
    return t


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(OUT / "diarize.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[], help="transcript stems (sha16)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--watch", action="store_true", help="resident: model loaded once, polls every 5 s")
    a = ap.parse_args()
    OUT = a.out

    import numpy as np, torch
    from pyannote.audio import Pipeline

    pipe = Pipeline.from_pretrained("pyannote/speaker-diarization-community-1", token=token())
    pipe.to(torch.device("cuda"))

    failed = set()  # watch mode: a file that failed is not retried by this process
    asr_log = OUT.parent / "asr.log"
    while True:
        tdir = OUT / "transcripts"
        todo = [p for p in sorted(tdir.glob("*.json"))
                if not p.name.endswith(".diar.json") and not p.with_suffix(".diar.json").exists()
                and (not a.only or p.stem in a.only) and p.stem not in failed]
        if a.limit:
            todo = todo[:a.limit]
        if todo or not a.watch:
            log(f"START {len(todo)} transcripts")
        for k, tp in enumerate(todo, 1):
            doc = json.loads(tp.read_text(encoding="utf-8"))
            t0 = time.time()
            try:
                b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(OUT / "audio" / doc["audio"]), "-f", "f32le",
                                    "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
                wav = torch.from_numpy(np.frombuffer(b, np.float32).copy()).unsqueeze(0)
                res = pipe({"waveform": wav, "sample_rate": SR})
                ann = getattr(res, "speaker_diarization", res)
                turns = [{"start": round(s.start, 2), "end": round(s.end, 2), "speaker": spk}
                         for s, _, spk in ann.itertracks(yield_label=True)]
            except Exception as e:
                failed.add(tp.stem)
                log(f"FAIL {tp.stem} {doc.get('name', '')[:50]}: {e!r}")
                continue
            def who(s, e):
                best, best_ov = None, 0.0
                for t in turns:
                    ov = min(e, t["end"]) - max(s, t["start"])
                    if ov > best_ov:
                        best, best_ov = t["speaker"], ov
                if best is None:  # word in a gap: nearest turn
                    mid = (s + e) / 2
                    near = min(turns, key=lambda t: min(abs(t["start"] - mid), abs(t["end"] - mid)), default=None)
                    best = near["speaker"] if near else None
                return best

            utts = []
            for seg in doc["segments"]:
                seg["speaker"] = who(seg["start"], seg["end"])
                for ws, we, w in seg.get("words") or [[seg["start"], seg["end"], " " + seg["text"]]]:
                    spk = who(ws, we)
                    if utts and utts[-1]["speaker"] == spk and ws - utts[-1]["end"] < 2.0:
                        utts[-1]["end"], utts[-1]["text"] = we, utts[-1]["text"] + w
                    else:
                        utts.append({"start": ws, "end": we, "speaker": spk, "text": w})
            for u in utts:
                u["text"] = u["text"].strip()
            doc["utterances"] = utts
            el = time.time() - t0
            speakers = sorted({t["speaker"] for t in turns})
            doc["speakers"] = speakers
            doc["diarization"] = {"model": "pyannote/speaker-diarization-community-1", "elapsed_s": round(el, 1)}
            tmp = tp.with_suffix(".tmp")
            tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=0), encoding="utf-8")
            os.replace(tmp, tp)
            tp.with_suffix(".diar.json").write_text(json.dumps({"turns": turns}, ensure_ascii=False), encoding="utf-8")
            tp.with_suffix(".txt").write_text("\n".join(f"[{u['start']:.0f}s {u['speaker'] or '?'}] {u['text']}"
                                                        for u in utts), encoding="utf-8")
            log(f"OK {k}/{len(todo)} {doc.get('name', '')[:50]} {doc['duration_s'] / 60:.1f} min in {el:.0f}s "
                f"({doc['duration_s'] / max(el, 1e-6):.0f}x) speakers={len(speakers)} turns={len(turns)}")
        if not a.watch:
            break
        if not todo:
            if asr_log.exists() and "ASR LOOP END" in asr_log.read_text(encoding="utf-8", errors="replace"):
                break
            time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
