#!/usr/bin/env python3
"""ESCAPE THE RINGS format.  python3 render_rings.py rings_solo [rings_duel ...]"""
import sys

from butterfly.rings import run

if __name__ == "__main__":
    for p in sys.argv[1:] or ["rings_solo"]:
        run(p)
