#!/usr/bin/env python3
"""Format 4 - ball parkour probe videos (15 s, 1080x1920, 60 fps).

    python3 render_parkour.py 2d   -> output/01_Domino_Drop_Tower_2D.mp4
    python3 render_parkour.py 3d   -> output/02_Neon_Rail_Run_3D.mp4

Writes the video, its caption (5 hashtags, unique - captions/history.json) and prints a report.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from butterfly.caption import caption_text, make_caption  # noqa: E402
from butterfly.satisfy.common import encode  # noqa: E402

POOLS = {
    "hooks": [
        "One shot. No resets. Watch the ending.",
        "This ball had exactly one chance.",
        "Everything had to go right for this.",
        "The last second is why you rewatch it.",
        "One tiny miss and it is over.",
        "Physics did not have to go this hard.",
    ],
    "ctas": [
        "Did you think it would make it?",
        "Rate the landing 1-10.",
        "Watch it twice and spot the closest call.",
        "Which part got you - the hammer or the jump?",
    ],
    "core_tags": ["#satisfying", "#marblerun", "#chainreaction", "#physics", "#oddlysatisfying"],
    "extra_tags": ["#parkour", "#asmr", "#simulation", "#fyp", "#satisfyingvideo", "#ballrun", "#marble"],
}
BY_MODE = {
    "2d": {"middles": [
        "A hammer near-miss, a domino run and a jump into the cup - all real physics.",
        "Every bounce, every domino, every click is simulated, nothing is faked.",
        "Chain reaction from top to bottom, one perfect landing at the end.",
        "Rolling, swinging, falling, flying - and then the slow motion.",
    ], "tags": ["#2danimation", "#gamephysics", "#domino", "#rubegoldberg"]},
    "3d": {"middles": [
        "A steep drop, a banked turn, a full loop, a swinging blade - and then the jump.",
        "Real rolling physics: the turns are banked exactly for its speed, the loop holds it upside down.",
        "Neon track, one chrome ball, one shot at the cup.",
        "The blade misses by a hair, the loop holds, and the jump decides everything.",
    ], "tags": ["#3danimation", "#cgi", "#neon", "#rollercoaster"]},
}


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "2d").lower()
    t0 = time.time()
    if mode == "2d":
        from butterfly.parkour import render2d as R
        name = "01_Domino_Drop_Tower_2D"
        rd = R.Renderer()
        mixer = R.build_audio(rd)
        story = {"format": "parkour2d", "landing_s": round(rd.v_land, 2)}
    else:
        from butterfly.parkour import render3d as R
        name = "02_Neon_Rail_Run_3D"
        rd = R.Renderer()
        mixer = R.build_audio(rd)
        story = {"format": "parkour3d", "landing_s": round(rd.v_land, 2)}
    out = ROOT / "output" / f"{name}.mp4"
    encode(rd.frame, mixer, out)
    m = BY_MODE["3d" if mode == "3d" else "2d"]
    pools = dict(POOLS, middles=m["middles"], extra_tags=POOLS["extra_tags"] + m["tags"])
    cap = make_caption(story, None, name, music=False, pools=pools)
    (ROOT / "output" / f"{name}_caption.txt").write_text(caption_text(cap) + "\n")
    print(f"{out}  ({time.time() - t0:.0f} s)")
    print(caption_text(cap))


if __name__ == "__main__":
    main()
