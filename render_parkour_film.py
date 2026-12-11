#!/usr/bin/env python3
"""Format 4 - full 3D ball-parkour film (~48 s). python3 render_parkour_film.py [name] [variant]"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from butterfly.caption import caption_text, make_caption  # noqa: E402
from butterfly.parkour import film3d  # noqa: E402

POOLS_NEON = {
    "hooks": [
        "It almost lost everything in the first second.",
        "Count how many times this ball should have failed.",
        "Watch it till the end, the last jump is crazy.",
        "This run had zero room for error.",
        "Spirals, loops, blades and one last jump.",
    ],
    "middles": [
        "Blades, a spiral, two loops, two lifts, a zig-zag wall and three jumps - every move is real rolling physics.",
        "Nothing is keyframed: the turns are banked for its real speed and every jump lands on the real flight path.",
        "From 3D to flat 2D and back - one ball, one run, no resets.",
    ],
    "ctas": [
        "Which part was the closest call?",
        "Did you breathe during the final jump?",
        "Rate this run 1-10.",
        "Watch it again and count the near misses.",
    ],
    "core_tags": ["#satisfying", "#marblerun", "#oddlysatisfying", "#physics", "#3danimation"],
    "extra_tags": ["#parkour", "#simulation", "#cgi", "#neon", "#rollercoaster", "#ballrun", "#satisfyingvideo",
                   "#loop", "#chillvibes"],
}


POOLS_SUNSET = {
    "hooks": [
        "One second in and it is already flying.",
        "This ball never stops for a single frame.",
        "Wait for the jump into the cup.",
        "Golden hour, one ball, zero mistakes.",
        "It jumps before you can even blink.",
    ],
    "middles": [
        "A double loop, a spiral, two lifts, six blades and three jumps - all real rolling physics.",
        "Every turn is banked for its real speed and every jump follows the true flight path.",
        "Flat 2D, then 3D again - one run from the first drop to the cup, no cuts in the physics.",
        "Six swinging blades and not one touch.",
    ],
    "ctas": [
        "Which moment got you?",
        "Would it make it a second time?",
        "Rate the landing 1-10.",
        "Loop or spiral - which was better?",
    ],
    "core_tags": ["#satisfying", "#marblerun", "#oddlysatisfying", "#physics", "#3danimation"],
    "extra_tags": ["#parkour", "#simulation", "#cgi", "#sunset", "#rollercoaster", "#ballrun", "#satisfyingvideo",
                   "#goldenhour", "#chillvibes", "#relaxing"],
}
POOLS = {"neon_gauntlet": POOLS_NEON, "sunset_sprint": POOLS_SUNSET}


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "03_Neon_Gauntlet_3D"
    variant = sys.argv[2] if len(sys.argv) > 2 else "neon_gauntlet"
    t0 = time.time()
    fm = film3d.Film(variant)
    mixer = film3d.build_audio(fm)
    out = ROOT / "output" / f"{name}.mp4"
    film3d.encode(fm, mixer, out)
    cap = make_caption({"format": "parkour_film", "duration": fm.n_frames / 60}, None, name, music=False, pools=POOLS[variant])
    (ROOT / "output" / f"{name}_caption.txt").write_text(caption_text(cap) + "\n")
    print(f"{out}  {fm.n_frames / 60:.2f} s  ({time.time() - t0:.0f} s)")
    print(caption_text(cap))


if __name__ == "__main__":
    main()
