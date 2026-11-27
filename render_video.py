#!/usr/bin/env python3
"""Render a "butterfly effect" bouncing-ball video.

Examples
  python3 render_video.py --preset neon_trails
  python3 render_video.py --preset rainbow_ring --seed 12 --melody ode_to_joy
  python3 render_video.py --preset mono_gear --preview          # fast 540x960 / 30 fps check
  python3 render_video.py --all                                 # every preset
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from butterfly.config import ROOT, load_config
from butterfly.pipeline import run


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", default="neon_trails", help="preset name in presets/ or path to a json")
    ap.add_argument("--all", action="store_true", help="render every preset in presets/")
    ap.add_argument("--seed", type=int, help="director seed (different seed = different story)")
    ap.add_argument("--spawn", type=float, nargs=2, metavar=("X", "Y"), help="skip the search, use this spawn")
    ap.add_argument("--melody", help="fur_elise | ode_to_joy | mountain_king")
    ap.add_argument("--title", help="top caption ('' to hide)")
    ap.add_argument("--bottom", help="bottom caption ('' to hide)")
    ap.add_argument("--watermark", help="dim centre watermark, e.g. your handle")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--preview", action="store_true", help="half resolution, 30 fps (fast check)")
    ap.add_argument("--seconds", type=float, help="only render the first N seconds")
    ap.add_argument("--out", help="output .mp4 (default output/<preset>_s<seed>.mp4)")
    a = ap.parse_args(argv)

    presets = sorted(p.stem for p in (ROOT / "presets").glob("*.json")) if a.all else [a.preset]
    for preset in presets:
        ov: dict = {"director": {}, "audio": {}, "text": {}, "style": {}, "video": {}}
        if a.seed is not None:
            ov["director"]["seed"] = a.seed
        if a.spawn:
            ov["director"]["spawn"] = list(a.spawn)
        if a.melody:
            ov["audio"]["melody"] = a.melody
        if a.no_audio:
            ov["audio"]["enabled"] = False
        if a.title is not None:
            ov["text"]["title"] = a.title
        if a.bottom is not None:
            ov["text"]["bottom"] = a.bottom
        if a.watermark is not None:
            ov["style"]["watermark"] = a.watermark
        if a.preview:
            # physics stays at 480 Hz (substeps doubled) so the story is IDENTICAL to the full render
            ov["video"].update({"width": 540, "height": 960, "fps": 30, "substeps": 16, "preset": "veryfast"})
        cfg = load_config(preset, ov)
        fps = cfg["video"]["fps"]
        max_frames = int(a.seconds * fps) if a.seconds else None
        name = Path(preset).stem
        out = a.out if (a.out and not a.all) else str(
            ROOT / "output" / f"{name}_s{cfg['director']['seed']}{'_preview' if a.preview else ''}.mp4")
        run(cfg, out, max_frames=max_frames, caption=not a.preview)


if __name__ == "__main__":
    sys.exit(main())
