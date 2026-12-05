"""Plinko chain - "Sunset" variant (2026-12-05), same rules as plinko_chain.py:
no 0 slots, a landing in slot N releases exactly N balls, start with 1 ball.

What changed vs. v2 (video got 0 views):
* TikTok SAFE ZONE: board 800 px wide (x 140..940) -> the like/comment/share column on the right
  (x > ~950) never covers a slot; slots end at y 1468 (caption area starts ~1500); counter below
  the top bar (y > 250).
* Hook: the video starts in the middle of the first fall -> first landing after ~1 s.
* Faster arc: first x100 at ~22 s, second x100 at ~30 s, 40 s total.
* New look: warm sunset (plum -> black, amber glow, soft bokeh), candy/gold balls, new slot colours.
"""
from __future__ import annotations

import math

import cairo
import numpy as np

from . import plinko as P

P.R = 6.0
P.configure(dx=800 / 24, dy=36.0, top_y=600.0, hole_y=505.0, slot_h=54)
from . import plinko_chain as C          # noqa: E402
from . import plinko_multi as M          # noqa: E402
from .common import H, W, _KEEP, hsv      # noqa: E402

M.DURATION = 40.0
M.T_OFFSET = 1.7
M.STARS = 0
M.COUNTER_Y = 380
M.PORTAL = (1.0, 0.62, 0.15)
M.PIN_GLOW = (1.0, 0.75, 0.3)
M.PIN_HALO = (1.0, 0.82, 0.55)
M.NEON = [hsv(45, 0.85, 1.0), hsv(10, 0.75, 1.0), hsv(335, 0.65, 1.0), hsv(28, 0.9, 1.0), hsv(40, 0.15, 1.0),
          hsv(18, 0.45, 1.0)]
C.DURATION = M.DURATION + M.T_OFFSET
C.BIG_TIMES = [24.0, 32.0]


def target_pop(t):
    if t < 7:
        return 1.0
    if t < 15:
        return 1 + (t - 7) / 8 * 4
    if t < 25:
        return 5 + (t - 15) / 10 * 10
    if t < 33:
        return 115 + (t - 25) / 8 * 85
    return 300 + (t - 33) / 10 * 150


C.target_pop = target_pop
SLOT_COLS = {1: hsv(330, 0.35, 0.80), 2: hsv(350, 0.55, 0.95), 3: hsv(10, 0.70, 1.0), 5: hsv(25, 0.80, 1.0),
             10: hsv(40, 0.85, 1.0), 15: hsv(52, 0.80, 1.0), 25: hsv(170, 0.60, 1.0), 50: hsv(192, 0.70, 1.0),
             100: hsv(285, 0.55, 1.0)}


def _slot_col(v):
    return SLOT_COLS[v]


def _background(self):
    """Warm dusk: plum top -> near black, amber glow rising behind the slots, soft bokeh."""
    rng = np.random.default_rng(21)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    k = (yy / H)[..., None]
    img = np.array([0.10, 0.03, 0.10], np.float32) * (1 - k) + np.array([0.02, 0.01, 0.02], np.float32) * k
    glow = np.exp(-(((xx - W / 2) / 620) ** 2 + ((yy - 1500) / 380) ** 2))[..., None]
    img += glow * np.array([0.30, 0.12, 0.04], np.float32)
    for _ in range(22):                                 # out-of-focus lights
        cx, cy, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(25, 90)
        col = np.array([hsv(rng.uniform(5, 50), 0.6, 1.0)], np.float32)[0]
        d = np.hypot(xx - cx, yy - cy)
        img += (np.clip(1 - d / r, 0, 1) ** 0.6 * rng.uniform(0.02, 0.05))[..., None] * col
    img = img * 255 + rng.uniform(-1, 1, img.shape) + rng.uniform(-1, 1, img.shape)
    rgb = np.clip(np.round(img), 0, 255).astype(np.uint8)
    bgra = np.empty((H, W, 4), np.uint8)
    bgra[..., 0], bgra[..., 1], bgra[..., 2], bgra[..., 3] = rgb[..., 2], rgb[..., 1], rgb[..., 0], 255
    buf = bytearray(bgra.tobytes())
    _KEEP.append(buf)
    return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, W, H, W * 4)


M.Chain.slot_col = staticmethod(_slot_col)
M.Chain._galaxy = _background


def render(out_path, lib=None):
    return C.render(out_path, lib)
