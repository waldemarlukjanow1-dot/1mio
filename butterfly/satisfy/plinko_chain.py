"""Plinko CHAIN v2 (2026-12-05, user rules):
* no 0 slots - every slot releases at least 1 ball
* balls are ONLY released when a ball lands: slot "N" releases exactly N new balls from the
  hole at that moment (a quick burst, first ball exactly at the landing frame)
* start: 1 ball; smaller balls (like the user's reference picture)

Which slot a ball lands in comes from real physics drops (library). The director only
chooses WHICH real drop each ball uses, steering a tension curve for the number of balls
on the board; the x100 is the first landing after BIG_AT.
"""
from __future__ import annotations

import math
import random

from . import plinko as P

P.R = 6.0                                        # smaller balls (reference picture)
from . import plinko_multi as M                  # noqa: E402  (sets the slower physics)

VALUES = [100, 50, 25, 15, 10, 5, 3, 2, 1, 1, 1, 1, 1, 1, 1, 1, 2, 3, 5, 10, 15, 25, 50, 100]
M.VALUES = VALUES
M.LABEL = "BALLS"
M.DANGER = False
DURATION = 43.0
BIG_AT = 31.0
BIG_TIMES = [BIG_AT]              # landings that are forced to hit a x100 slot
FALL = 3.3


def burst_gap(n):
    return min(0.09, 1.6 / max(n, 1))            # 100 balls leave the hole within ~1.6 s


def target_pop(t):
    """Balls on the board: one lonely ball for a while, then slowly more, x100 at BIG_AT."""
    if t < 13:
        return 1.0
    if t < 21:
        return 1 + (t - 13) / 8 * 3
    if t < BIG_AT + 1:
        return 4 + (t - 21) / (BIG_AT + 1 - 21) * 10
    return 115 + (t - BIG_AT - 1) / (DURATION + FALL - BIG_AT - 1) * 240   # rain keeps growing to ~350


def plan(lib, seed=7):
    """Event-driven: a ball released at t0 with drop (seed, slot, tl) lands at t0+tl and then
    releases VALUES[slot] new balls. Returns [(t0, seed, slot, tl, parent_index)]."""
    rng = random.Random(seed)
    natural = [(slot, c) for slot, cs in lib.items() for c in cs]
    by_val = {}
    for slot, cs in lib.items():
        by_val.setdefault(VALUES[slot], []).extend((slot, c) for c in cs)
    balls = []
    pending = [(0.0, None)]                       # (release time, parent)
    big_times = list(BIG_TIMES)
    while pending:
        pending.sort()
        t0, parent = pending.pop(0)
        if t0 >= DURATION:
            continue
        on_board = sum(1 for b in balls if b[0] <= t0 < b[0] + b[3]) + 1
        land_guess = t0 + FALL
        big_done = len(big_times) < len(BIG_TIMES)
        if big_times and land_guess >= big_times[0]:
            v = 100
            big_times.pop(0)
        else:
            ratio = target_pop(land_guess) / on_board
            allowed = [1, 2] if land_guess < 21 else [1, 2, 3, 5] if not big_done else [1, 2, 3, 5, 10, 15]
            lo = max([a for a in allowed if a <= ratio], default=1)
            hi = min([a for a in allowed if a >= ratio], default=allowed[-1])
            v = lo if hi == lo or rng.random() > (ratio - lo) / (hi - lo) else hi
        slot, (s, tl) = rng.choice(by_val[v])
        idx = len(balls)
        balls.append((t0, s, slot, tl, parent))
        land = t0 + tl
        n = VALUES[slot]
        for k in range(n):                        # the landing releases exactly n balls
            pending.append((land + k * burst_gap(n), idx))
    return [b[:4] for b in sorted(balls)]


def render(out_path, lib=None):
    M.plan = plan
    return M.render(out_path, lib)


def _counts(self, t):
    """Counter = balls released so far (every one of them came out of a landing)."""
    return sum(1 for b in self.balls if b["t0"] <= t), 0


def _ball_sprite(self, col):
    """Small glossy marble with only a faint halo (like the reference picture)."""
    import cairo
    from .common import mix
    s = 32
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
    c = cairo.Context(surf)
    g = cairo.RadialGradient(s / 2, s / 2, P.R * 0.8, s / 2, s / 2, P.R * 2.2)
    g.add_color_stop_rgba(0, *col, 0.35)
    g.add_color_stop_rgba(1, *col, 0)
    c.set_source(g)
    c.arc(s / 2, s / 2, P.R * 2.2, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.35)
    c.arc(s / 2 + 1.2, s / 2 + 1.8, P.R, 0, 2 * math.pi)
    c.fill()
    gb = cairo.RadialGradient(s / 2 - 2, s / 2 - 2, 0.5, s / 2, s / 2, P.R)
    gb.add_color_stop_rgb(0, *mix(col, (1, 1, 1), 0.75))
    gb.add_color_stop_rgb(0.5, *col)
    gb.add_color_stop_rgb(1, *mix(col, (0, 0, 0), 0.35))
    c.set_source(gb)
    c.arc(s / 2, s / 2, P.R, 0, 2 * math.pi)
    c.fill()
    return surf


M.Chain.counts = _counts
M.Chain._ball_sprite = _ball_sprite
