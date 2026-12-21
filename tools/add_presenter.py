"""Put a presenter camera recording in the bottom-right corner of the demo and use its voice.

Usage: python3 tools/add_presenter.py <presenter video> [--offset SECONDS]

The presenter claps once, then starts the silent demo. The clap (first loud peak) is lined up
with the demo's start; --offset overrides the detected sync point (seconds into the presenter
file where the demo started). Writes demo/bingate-demo-presenter.mp4.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo" / "bingate-demo.mp4"
OUT = ROOT / "demo" / "bingate-demo-presenter.mp4"
LEAD_IN = 1.2  # the demo's first narration starts 1.2 s in


def dur(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def clap_time(path):
    """First 50 ms window louder than -12 dBFS in the first 20 s."""
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-t", "20", "-i", str(path), "-af",
         "asetnsamples=2205,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    t = None
    for line in out.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"Peak_level=(-?[\d.]+|-inf)", line)
        if m and t is not None and m.group(1) != "-inf" and float(m.group(1)) > -12:
            return t
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("presenter")
    ap.add_argument("--offset", type=float, default=None, help="seconds into the presenter file where the demo started")
    a = ap.parse_args()
    src = Path(a.presenter).expanduser()
    if a.offset is None:
        clap = clap_time(src)
        if clap is None:
            sys.exit("no clap found; pass --offset")
        start = clap + 0.8  # the demo was pressed shortly after the clap
        print(f"clap at {clap:.2f}s, syncing demo start to {start:.2f}s")
    else:
        start = a.offset
    total = dur(DEMO)
    # Presenter: 400x225 (16:9 crop of whatever came in), white border, 28 px from the bottom-right corner.
    fc = (
        f"[1:v]trim=start={start}:duration={total},setpts=PTS-STARTPTS,"
        "scale=400:225:force_original_aspect_ratio=increase,crop=400:225,"
        "pad=408:233:4:4:white[cam];"
        "[0:v][cam]overlay=W-w-28:H-h-28[v];"
        f"[1:a]atrim=start={start}:duration={total},asetpts=PTS-STARTPTS,"
        "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100[a]"
    )
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", str(DEMO), "-i", str(src),
        "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(OUT),
    ], check=True)
    print("wrote", OUT, round(dur(OUT), 1), "s")


if __name__ == "__main__":
    main()
