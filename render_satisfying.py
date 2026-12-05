#!/usr/bin/env python3
"""Format 3 - 15 s satisfying test videos (seamless loops).
python3 render_satisfying.py            # all three
python3 render_satisfying.py 2          # only video 2
"""
import sys

from butterfly.satisfy import galton, marbling, precision

VIDEOS = {
    "1": (precision.render, "output/Testvideo_01_Perfect_Precision.mp4"),
    "2": (galton.render, "output/Testvideo_02_Mesmerizing_Physics.mp4"),
    "3": (marbling.render, "output/Testvideo_03_Unexpected_Satisfying.mp4"),
}

if __name__ == "__main__":
    for k in sys.argv[1:] or VIDEOS:
        fn, out = VIDEOS[k]
        print(fn(out))
