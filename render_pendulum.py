#!/usr/bin/env python3
"""Format 6 - "Pendulum Wave": 16 glowing orbs, exact large-angle pendulum physics, perfect loop.

    python3 render_pendulum.py [name] [preset.json] [--frames N]

1. solves the pendulum lengths for the exact (elliptic-integral) periods (butterfly/pendulum/wave.py)
2. verifies them with an independent RK4 integration (prints the report)
3. renders the 3D film + the notes played by the light gate (butterfly/pendulum/film.py)
4. writes the caption (5 hashtags, never repeated) to output/<name>_caption.txt
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from butterfly.caption import caption_text, make_caption  # noqa: E402
from butterfly.pendulum import film as PF  # noqa: E402
from butterfly.pendulum import wave as PW  # noqa: E402

POOLS = {
    "hooks": [
        "Wait for them to line up again.",
        "16 pendulums, one rule - and they write their own song.",
        "Nobody touches them. Watch what happens at the end.",
        "Every orb that crosses the middle plays a note.",
        "It looks random. It isn't.",
    ],
    "middles": [
        "Each string is a little shorter, so each orb swings a little faster - after {cycle} seconds they all meet again.",
        "The longest one swings {n0} times, the shortest {nmax} times, and the music is just them crossing the light.",
        "Snake, two rows, three rows, chaos - and then a perfect line.",
        "Real pendulum physics, no edits: the loop closes by itself after {cycle} seconds.",
    ],
    "ctas": [
        "Did you catch the moment they split into two rows?",
        "Watch it twice - the loop is seamless.",
        "Which pattern was your favourite?",
        "Send this to someone who needs to calm down.",
        "Sound on, and tell me when it clicked for you.",
    ],
    "core_tags": ["#satisfying", "#pendulumwave", "#oddlysatisfying", "#physics"],
    "extra_tags": ["#science", "#asmr", "#satisfyingvideo", "#3danimation", "#relaxing", "#mesmerizing", "#loop",
                   "#stem", "#calming", "#sciencetok"],
}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = args[0] if args else "06_Pendulum_Wave"
    preset = args[1] if len(args) > 1 else str(ROOT / "presets" / "pendulum_wave.json")
    frames = int(sys.argv[sys.argv.index("--frames") + 1]) if "--frames" in sys.argv else None
    cfg = PW.load_config(preset)
    t0 = time.time()
    wave = PW.Wave(cfg)
    for row in wave.table():
        print(row)
    print("verify:", json.dumps({k: float(v) for k, v in PW.verify(wave).items()}))
    fm = PF.PendulumFilm(wave, cfg)
    print("safe zone:", fm.safe_zone_report())
    mixer = PF.build_audio(fm)
    out_dir = ROOT / "output"
    out = out_dir / f"{name}.mp4"
    PF.encode(fm, mixer, out, frames=frames)
    facts = {"cycle": int(round(wave.T)), "n0": cfg["n0"], "nmax": cfg["n0"] + cfg["n"] - 1}
    pools = json.loads(json.dumps(POOLS))
    for k in ("hooks", "middles", "ctas"):
        pools[k] = [s.replace("{cycle}", str(facts["cycle"])).replace("{n0}", str(facts["n0"]))
                    .replace("{nmax}", str(facts["nmax"])) for s in pools[k]]
    if frames is None:
        cap = make_caption({"format": "pendulum", "duration": fm.T}, "", name, music=True, pools=pools)
        (out_dir / f"{name}_caption.txt").write_text(caption_text(cap) + "\n")
        print(caption_text(cap))
    print(f"{out}  {fm.n_frames / 60:.2f} s  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
