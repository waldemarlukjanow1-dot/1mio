"""Testvideo 01 - PERFECT PRECISION: "Spectrum Sort".

112 glossy 3D tiles start scrambled and sort themselves into a perfect rainbow
gradient with a sorting NETWORK: every step, all compare-and-swap pairs move at
the same time (perfectly synchronised, symmetric). Phase A sorts every row,
phase B every column - mathematically guaranteed to end perfect because the
scramble keeps exactly one tile of each target column per row.

Then: a completion "lock", two light waves across the finished gradient, and a
diagonal card-flip that reveals the scrambled backside = the exact first frame.
"""
from __future__ import annotations

import math
import random

import cairo

from .common import (FPS, H, N_FRAMES, W, Mixer, bell, dithered_bg, ease, encode, hsv, major_hz, mallet, mix,
                     penta_hz, rrect, thunk, tick, whoosh)

COLS, ROWS = 8, 14
PITCH = 112
TILE = 96
RADIUS = 20
X0 = (W - COLS * PITCH) / 2 + (PITCH - TILE) / 2
Y0 = (H - ROWS * PITCH) / 2 + (PITCH - TILE) / 2 + 10

STEP = 0.40            # seconds per sorting-network step
A_START = 0.0
B_START = COLS * STEP + 0.2
LOCK_T = B_START + ROWS * STEP + 0.05
WAVE1_T = LOCK_T + 0.45
WAVE2_T = WAVE1_T + 2.0
FLIP_T = 13.70
SPR_PAD = 40


def target_color(r, c):
    """Finished picture: a diagonal rainbow, rich but not neon."""
    h = 350 - 300 * (r / (ROWS - 1)) - 40 * (c / (COLS - 1))
    return hsv(h, 0.72, 0.96)


def build(seed=11):
    rng = random.Random(seed)
    # scramble: shuffle inside every column, then inside every row
    grid = [[r * COLS + c for c in range(COLS)] for r in range(ROWS)]
    for c in range(COLS):
        col = [grid[r][c] for r in range(ROWS)]
        rng.shuffle(col)
        for r in range(ROWS):
            grid[r][c] = col[r]
    for r in range(ROWS):
        rng.shuffle(grid[r])
    start = [row[:] for row in grid]
    steps = []  # (t0, kind, swaps, grid_before)
    t = A_START
    for k in range(COLS):  # odd-even transposition sort on all rows at once (key = target column)
        before = [row[:] for row in grid]
        swaps = []
        for r in range(ROWS):
            for c in range(k % 2, COLS - 1, 2):
                a, b = grid[r][c], grid[r][c + 1]
                if a % COLS > b % COLS:
                    grid[r][c], grid[r][c + 1] = b, a
                    swaps.append(("row", r, c))
        steps.append((t, swaps, before))
        t += STEP
    t = B_START
    for k in range(ROWS):  # all columns at once (key = target row)
        before = [row[:] for row in grid]
        swaps = []
        for c in range(COLS):
            for r in range(k % 2, ROWS - 1, 2):
                a, b = grid[r][c], grid[r + 1][c]
                if a // COLS > b // COLS:
                    grid[r][c], grid[r + 1][c] = b, a
                    swaps.append(("col", r, c))
        steps.append((t, swaps, before))
        t += STEP
    assert all(grid[r][c] == r * COLS + c for r in range(ROWS) for c in range(COLS)), "sort failed"
    return start, steps, grid


class Precision:
    def __init__(self):
        self.start, self.steps, self.final = build()
        self.bg = dithered_bg((0.13, 0.12, 0.15), (0.015, 0.015, 0.02), cy=H * 0.48)
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.ctx = cairo.Context(self.surface)
        self._sprites: dict = {}

    # -------------------------------------------------------------- drawing
    def tile(self, x, y, col, scale=1.0, lift=0.0, sx=1.0, light=0.0):
        """Resting tiles come from a sprite cache (same pixels, ~20x faster)."""
        if scale == 1.0 and lift == 0.0 and sx == 1.0 and light == 0.0:
            spr = self._sprites.get(col)
            if spr is None:
                spr = cairo.ImageSurface(cairo.FORMAT_ARGB32, TILE + 2 * SPR_PAD, TILE + 2 * SPR_PAD)
                self._draw_tile(cairo.Context(spr), SPR_PAD, SPR_PAD, col, 1.0, 0.0, 1.0, 0.0)
                self._sprites[col] = spr
            self.ctx.set_source_surface(spr, x - SPR_PAD, y - SPR_PAD)
            self.ctx.paint()
            return
        self._draw_tile(self.ctx, x, y, col, scale, lift, sx, light)

    def _draw_tile(self, c, x, y, col, scale=1.0, lift=0.0, sx=1.0, light=0.0):
        """3D-looking tile: soft contact shadow (grows with lift), bevelled body, gloss."""
        s = TILE * scale
        cx, cy = x + TILE / 2, y + TILE / 2
        w = s * max(0.02, sx)
        # shadow: three soft layers, offset down-right, bigger + softer when lifted
        for k, al in ((1.0, 0.16), (0.7, 0.14), (0.4, 0.14)):
            grow = 4 + 10 * lift + 6 * k
            off = 6 + 18 * lift
            rrect(c, cx - w / 2 - grow / 2 + off * 0.4, cy - s / 2 - grow / 2 + off, w + grow, s + grow, RADIUS + grow / 2)
            c.set_source_rgba(0, 0, 0, al * (1 - 0.3 * lift))
            c.fill()
        body = mix(col, (1, 1, 1), light)
        edge = abs(sx) < 0.999
        g = cairo.LinearGradient(cx - w / 2, cy - s / 2, cx + w / 2, cy + s / 2)
        g.add_color_stop_rgb(0, *mix(body, (1, 1, 1), 0.22))
        g.add_color_stop_rgb(0.55, *body)
        g.add_color_stop_rgb(1, *mix(body, (0, 0, 0), 0.28 + (0.25 * (1 - abs(sx)) if edge else 0)))
        rrect(c, cx - w / 2, cy - s / 2, w, s, RADIUS * min(1, w / s + 0.2))
        c.set_source(g)
        c.fill_preserve()
        c.set_line_width(2)
        c.set_source_rgba(0, 0, 0, 0.25)
        c.stroke()
        # gloss band on the upper part
        gl = cairo.LinearGradient(0, cy - s / 2, 0, cy)
        gl.add_color_stop_rgba(0, 1, 1, 1, 0.30)
        gl.add_color_stop_rgba(1, 1, 1, 1, 0.0)
        rrect(c, cx - w / 2 + 5, cy - s / 2 + 4, max(1, w - 10), s * 0.45, RADIUS * 0.8)
        c.set_source(gl)
        c.fill()

    def pos(self, r, c):
        return X0 + c * PITCH, Y0 + r * PITCH

    def color_of(self, tid):
        return target_color(tid // COLS, tid % COLS)

    def render_frame(self, i):
        t = i / FPS
        c = self.ctx
        c.set_source_surface(self.bg, 0, 0)
        c.paint()
        # sorting state at time t: inside a step -> animate it, otherwise the state after the last step
        started = [st for st in self.steps if st[0] <= t]
        swaps, p = [], 0.0
        if not started:
            grid = self.start
        else:
            last = started[-1]
            if t < last[0] + STEP:
                grid, swaps = last[2], last[1]
                p = ease(min(1.0, (t - last[0]) / (STEP * 0.78)))
            else:
                grid = self._after(last)
        moving = {}
        for kind, r, cc in swaps:
            if kind == "row":
                moving[(r, cc)] = ((r, cc + 1), "up")
                moving[(r, cc + 1)] = ((r, cc), "down")
            else:
                moving[(r, cc)] = ((r + 1, cc), "up")
                moving[(r + 1, cc)] = ((r, cc), "down")
        lifted = []
        for r in range(ROWS):
            for cc in range(COLS):
                tid = grid[r][cc]
                x, y = self.pos(r, cc)
                if (r, cc) in moving:
                    (r2, c2), how = moving[(r, cc)]
                    x2, y2 = self.pos(r2, c2)
                    xx, yy = x + (x2 - x) * p, y + (y2 - y) * p
                    bump = math.sin(math.pi * p)
                    if how == "up":
                        # arc over the partner: sideways offset perpendicular to the move
                        if r2 == r:
                            yy -= bump * PITCH * 0.32
                        else:
                            xx -= bump * PITCH * 0.32
                        lifted.append((xx, yy, self.color_of(tid), 1 + 0.12 * bump, bump))
                    else:
                        self.tile(xx, yy, self.color_of(tid), 1 - 0.05 * bump, 0.0)
                    continue
                self.tile(x, y, *self._finale_style(r, cc, tid, t))
        for xx, yy, col, sc, lift in lifted:
            self.tile(xx, yy, col, sc, lift)
        self.surface.flush()
        return bytes(self.surface.get_data())

    def _after(self, step):
        idx = self.steps.index(step)
        return self.steps[idx + 1][2] if idx + 1 < len(self.steps) else self.final

    def _finale_style(self, r, cc, tid, t):
        """(colour, scale, lift, sx, light) for a resting tile, incl. lock, waves, flip."""
        col = self.color_of(tid)
        scale, light, sx = 1.0, 0.0, 1.0
        if LOCK_T <= t < LOCK_T + 0.25:                       # everything clicks into place
            scale = 1 - 0.05 * math.sin(math.pi * (t - LOCK_T) / 0.25)
        d1 = WAVE1_T + (r + cc) * 0.065                         # diagonal wave
        if d1 <= t < d1 + 0.38:
            k = math.sin(math.pi * (t - d1) / 0.38)
            scale += 0.13 * k
            light = max(light, 0.38 * k)
        ring = math.hypot(r - (ROWS - 1) / 2, (cc - (COLS - 1) / 2) * 1.0)
        d2 = WAVE2_T + ring * 0.11                             # radial wave from the centre
        if d2 <= t < d2 + 0.42:
            k = math.sin(math.pi * (t - d2) / 0.42)
            scale += 0.10 * k
            light = max(light, 0.30 * k)
        f0 = FLIP_T + (r + cc) * 0.045                          # card flip -> scrambled back side
        if t >= f0:
            q = min(1.0, (t - f0) / 0.36)
            sx = math.cos(math.pi * q)
            if q >= 0.5:
                col = self.color_of(self.start[r][cc])
            sx = abs(sx)
            scale *= 1 + 0.06 * math.sin(math.pi * q)
        return col, scale, 0.0, sx, light

    # -------------------------------------------------------------- sound
    def soundtrack(self):
        m = Mixer()
        rng = m.rng
        for k, (t0, swaps, _) in enumerate(self.steps):
            n = len(swaps)
            if n == 0:
                continue
            # a soft marimba note per step climbing a major scale = audible progress
            m.put(mallet(major_hz(k, 60), 0.8), t0 + 0.02, 0.55)
            # the swaps land together: a tight cluster of clicks when the tiles touch down
            land = t0 + STEP * 0.78
            for j in range(min(n, 10)):
                m.put(tick(2600 + 300 * rng.random(), rng, 0.8), land + rng.uniform(0, 0.012), 0.22)
            m.put(whoosh(0.28, 600, 3000, rng), t0, 0.05 + 0.004 * n)
        m.put(thunk(70), LOCK_T, 0.9)
        m.put(bell(major_hz(14, 60)), LOCK_T + 0.02, 0.35)
        for d in range(ROWS + COLS - 1):                        # wave 1: ascending pentatonic run
            m.put(bell(penta_hz(d, 67), 1.6), WAVE1_T + d * 0.065, 0.22)
        for j, semi in enumerate([0, 4, 7, 12, 16]):            # wave 2: major chord bloom
            m.put(bell(440 * 2 ** ((60 + semi - 69) / 12), 2.6), WAVE2_T + j * 0.09, 0.3)
        for d in range(ROWS + COLS - 1):                        # flip: soft card flaps
            m.put(whoosh(0.18, 900, 5000, rng), FLIP_T + d * 0.045, 0.12)
            m.put(tick(1800, rng, 0.4), FLIP_T + d * 0.045 + 0.18, 0.1)
        return m


def render(out_path):
    v = Precision()
    return encode(v.render_frame, v.soundtrack(), out_path)
