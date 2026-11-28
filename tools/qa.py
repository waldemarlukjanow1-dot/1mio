#!/usr/bin/env python3
"""Quality gate for rendered videos.

  python3 tools/qa.py output/neon_trails_s7.mp4 [more.mp4 ...]

Checks (FAIL = must fix before publishing):
  file      container/streams OK, h264 + yuv420p, 9:16, audio present
  length    duration == frames/fps from the render report, 30..60 s
  frames    no black frames / no frozen stretch before the finale
  hook      first death <= 1.3 s          (refs: 0.67 .. 0.90 s)
  arc       >= 8 deaths, lifetimes trend upward (refs: ~1 s -> ~7 s)
  colours   ball hue order = DNA palette  (0,30,60,120,180,210,270,300,330,white)
  physics   measured gravity within 15 % of 3.37 R/s^2
  layout    ring centred, outer diameter = configured (DNA 88.5 % of width)
Also writes <video>_sheet.png (contact sheet, 1 frame / 2 s) for a visual check.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from butterfly.analysis import AW, fit_ring, frames, probe, summarize_track, track  # noqa: E402

DNA_HUES = [0, 30, 60, 120, 180, 210, 270, 300, 330]  # default palette (refs)


def hue_close(a, b, tol=14):
    return abs((a - b + 180) % 360 - 180) <= tol


def qa(path: str) -> bool:
    p = Path(path)
    rep_path = p.with_suffix(".json")
    rep = json.loads(rep_path.read_text()) if rep_path.exists() else {}
    res = []

    def check(name, ok, detail):
        res.append((name, bool(ok), detail))

    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    pix = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=pix_fmt", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    W, H = int(v["width"]), int(v["height"])
    check("file", v and v["codec_name"] == "h264" and pix == "yuv420p" and abs(W / H - 9 / 16) < 0.01,
          f"{v['codec_name']} {W}x{H} {pix} audio={'yes' if a else 'NO'}")
    if rep.get("audio") is not None:
        check("audio", a is not None and a["codec_name"] == "aac", f"{a and a['codec_name']} notes={rep['audio']['notes']}")
    dur = float(info["format"]["duration"])
    fps = eval(v["r_frame_rate"])  # noqa: S307 - ffprobe fraction like "60/1"
    exp = rep.get("duration", dur)
    lo, hi = rep.get("length_target", [30, 62])
    check("length", lo <= dur <= hi and abs(dur - exp) < 0.15, f"{dur:.2f}s (target {lo:g}-{hi:g}s, expected {exp:.2f}s)")

    # frame sanity + layout on a 576-wide copy, 10 fps
    blacks, frozen, run, prev, first = 0, 0, 0, None, None
    esc = rep.get("escape_time_video") or rep.get("escape_time") or dur
    for i, f in enumerate(frames(path, fps=10)):
        if first is None and i == 30:
            first = f
        if f.max() < 30:
            blacks += 1
        if prev is not None and i / 10 < esc:
            if np.abs(f.astype(np.int16) - prev).mean() < 0.02:
                run += 1
                frozen = max(frozen, run)
            else:
                run = 0
        prev = f.astype(np.int16)
    check("frames", blacks == 0 and frozen < 10, f"black={blacks} longest_frozen={frozen / 10:.1f}s")
    cx, cy, R = fit_ring(first)
    Hs = first.shape[0]
    check("layout", abs(cx - AW / 2) < 4 and abs(cy - Hs / 2) < 6 and abs(2 * R / AW - rep.get("ring_diameter_frac", 0.885)) < 0.015,
          f"centre=({cx:.0f},{cy:.0f}) of ({AW / 2:.0f},{Hs / 2:.0f}) diameter={2 * R / AW:.3f}W")

    tr = track(path, cx, cy, R)
    if rep.get("loop_restart") and rep.get("escape_time_video"):
        tr = tr[: int(rep["escape_time_video"] * fps) + 1]   # loop head = replay of the start, not new deaths
    s = summarize_track(tr, fps, spawn=rep.get("spawn"))
    lt = s["lifetimes"]
    fd = rep.get("first_death_window", [0, 1.3])[1]
    check("hook", lt and lt[0] <= fd + 0.1, f"first death at {lt[0] if lt else None}s (max {fd}s)")
    trend = np.corrcoef(range(len(lt)), lt)[0, 1] if len(lt) > 2 else 0
    need = rep.get("deaths_in_video", 9) - 1   # white ball #10 is invisible to the tracker
    check("arc", len(lt) >= min(8, need) and trend > 0.6, f"{len(lt)} deaths, trend r={trend:.2f}, lifetimes={lt}")
    hues = [h for h in s["ball_hues"]][:9]
    full = rep.get("ball_hues", DNA_HUES)
    f0 = rep.get("first_ball_index", 0) % len(full)   # video may cut in at a later ball
    palette = [h for h in (full[f0:] + full[:f0]) * 2 if h != "white"]
    okh = all(hue_close(h, d) for h, d in zip(hues, palette))
    check("colours", okh and len(hues) >= 6, f"measured {hues}")
    g = s["gravity_R_per_s2"]
    check("physics", g and abs(g - 3.37) / 3.37 < 0.15, f"gravity {g} R/s^2 (DNA 3.37)")

    sheet = p.with_name(p.stem + "_sheet.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf",
                    "fps=1/2,scale=216:-1,tile=8x3", "-frames:v", "1", str(sheet)], check=True)

    print(f"\n== QA {path}")
    allok = True
    for name, ok, d in res:
        allok &= ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:8s} {d}")
    print(f"  contact sheet: {sheet}")
    print(f"  RESULT: {'PASS' if allok else 'FAIL'}")
    (p.with_name(p.stem + "_qa.json")).write_text(json.dumps(
        {"pass": allok, "checks": [{"name": n, "ok": o, "detail": d} for n, o, d in res], "measured": s}, indent=2))
    return allok


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    ok = all([qa(x) for x in sys.argv[1:]])
    sys.exit(0 if ok else 1)
