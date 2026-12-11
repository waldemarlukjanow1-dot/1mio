#!/usr/bin/env python3
"""Format 5 - "Jingle Wall" musical wall parkour.

    python3 render_wallrun.py [name] [preset.json] [--frames N]

1. plans the course from the music (butterfly/parkour/wallrun.py) - cached in output/<name>_plan.pkl
2. verifies it with an independent collision simulation (prints the report)
3. renders the 3D film + synthesised Jingle Bells (butterfly/parkour/wallrender.py)
4. writes the caption (5 hashtags, never repeated) to output/<name>_caption.txt
"""
from __future__ import annotations

import json
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from butterfly.caption import caption_text, make_caption  # noqa: E402
from butterfly.parkour import wallrender as WRR  # noqa: E402
from butterfly.parkour import wallrun as WR  # noqa: E402

POOLS = {
    "hooks": [
        "Every bounce is the next note.",
        "Turn the sound on - the ball is playing Jingle Bells.",
        "This marble plays the whole song by itself.",
        "No piano, no edits - just one marble and a wall.",
        "Listen to where it lands.",
    ],
    "middles": [
        "Each bar is tuned to one note and the course was built backwards from the melody.",
        "The colour of every bar is its note - follow the yellow ones in the chorus.",
        "Real bounce physics: the bars sit exactly where the marble falls on the beat.",
        "One marble, {hits} notes, one gift box at the very end.",
    ],
    "ctas": [
        "Did it land in the box?",
        "Which part did you hum along to?",
        "Watch it again and count the bounces.",
        "Send this to someone who loves Christmas.",
        "Should it play another song next?",
    ],
    "core_tags": ["#satisfying", "#christmas", "#marblerun", "#oddlysatisfying"],
    "extra_tags": ["#asmr", "#physics", "#3danimation", "#christmasmusic", "#xmas", "#satisfyingvideo",
                   "#musicalmarble", "#cozy", "#holidayvibes"],
}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = args[0] if args else "05_Jingle_Wall_3D"
    preset = args[1] if len(args) > 1 else str(ROOT / "presets" / "wallrun_jingle.json")
    frames = None
    if "--frames" in sys.argv:
        frames = int(sys.argv[sys.argv.index("--frames") + 1])
    cfg = WR.load_config(preset)
    out_dir = ROOT / "output"
    out_dir.mkdir(exist_ok=True)
    plan_path = out_dir / f"{name}_plan.pkl"
    t0 = time.time()
    if plan_path.exists():
        run = pickle.loads(plan_path.read_bytes())
        WR.G_CUR[0] = run.pl.G
    else:
        run = WR.Planner(cfg).plan()
        plan_path.write_bytes(pickle.dumps(run))
    print(f"plan ready ({time.time() - t0:.0f} s): {len(run.hits())} notes, {len(run.bars)} bars")
    rep = WR.verify(run)
    rep.pop("errs_ms", None)
    print("verify:", json.dumps(rep))
    fm = WRR.WallFilm(run, cfg)
    mixer = WRR.build_audio(fm)
    out = out_dir / f"{name}.mp4"
    WRR.encode(fm, mixer, out, frames=frames)
    n_hits = len(run.hits())
    pools = json.loads(json.dumps(POOLS).replace("{hits}", str(n_hits)))
    cap = make_caption({"format": "wallrun", "duration": fm.n_frames / 60}, "jingle_bells", name, music=True,
                       pools=pools)
    (out_dir / f"{name}_caption.txt").write_text(caption_text(cap) + "\n")
    print(f"{out}  {fm.n_frames / 60:.2f} s  ({time.time() - t0:.0f} s)")
    print(caption_text(cap))


if __name__ == "__main__":
    main()
