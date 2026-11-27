#!/usr/bin/env python3
"""Measure a reference video the same way the 3 original references were
measured, so new references can be compared to the DNA in docs/VISUAL_DNA.md.

  python3 tools/analyze_reference.py ref.mov [ref2.mov ...] [--sheet]

Prints (in ring-radius units R and seconds): ring centre + diameter / width,
spawn point, death times & lifetimes, ball hue order, gravity.
--sheet also writes <video>_sheet.png (1 frame / 2 s).
Requires: ffmpeg, numpy, scipy (pip install scipy) for blob labelling.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from butterfly.analysis import AW, fit_ring, frames, probe, summarize_track, track  # noqa: E402


def analyze(path: str, sheet: bool) -> dict:
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    fps = eval(v["r_frame_rate"])  # noqa: S307
    for i, f in enumerate(frames(path, fps=10)):
        if i == 30:
            break
    cx, cy, R = fit_ring(f)
    s = summarize_track(track(path, cx, cy, R), fps)
    out = {
        "file": path, "size": f"{v['width']}x{v['height']}", "fps": fps,
        "duration": float(info["format"]["duration"]),
        "ring_centre_frac": [round(cx / AW, 3), round(cy / f.shape[0], 3)],
        "ring_diameter_frac": round(2 * R / AW, 3), **s,
    }
    if sheet:
        p = Path(path)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", "fps=1/2,scale=192:-1,tile=6x4",
                        "-frames:v", "1", str(p.with_name(p.stem + "_sheet.png"))], check=True)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(2)
    for a in args:
        print(json.dumps(analyze(a, "--sheet" in sys.argv), indent=2))
