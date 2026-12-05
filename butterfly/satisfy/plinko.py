"""Plinko pyramid probe (2026-12-05).

One ball drops from the hole at the top, bounces through a pyramid of pins and
lands in one of 24 score slots (x100 outside ... x0 in the middle). The next ball
is released only when the previous one has landed. Score = sum of multipliers.

Each ball is a real physics run (gravity, pin collisions with restitution, light
rolling resistance). Because only one ball is on the board at a time, the balls
never interact - so the director can pick, from thousands of simulated drops,
the ones that tell the best story (start in the middle, build up, big hit last).
"""
from __future__ import annotations

import math
import random

import cairo
import numpy as np

from .common import (FPS, H, N_FRAMES, SR, W, Mixer, _t, bell, dithered_bg, ease, ease_out, encode, glass_tick,
                     hsv, mix, penta_hz, rrect, thunk, tick)

MULTS = [100, 75, 50, 30, 10, 9, 8, 7, 6, 5, 0, 0, 0, 0, 5, 6, 7, 8, 9, 10, 30, 50, 75, 100]
NS = len(MULTS)                       # 24 slots
DX = 43.0                             # pin spacing = slot width
ROWS = NS - 2                         # top row has 3 pins, bottom row 25 pins -> 23 rows
DY = 40.0
TOP_Y = 610.0
R, PR = 10.0, 4.5
G = 8000.0
DRAG = 1.5
REST = 0.2
SLOT_Y = TOP_Y + (ROWS - 1 + 1) * DY + 22      # top edge of the slot boxes
SLOT_H = 62
HOLE_Y = 500.0
GAP_AFTER_LAND = 0.12


def pins():
    out = []
    for k in range(ROWS + 1):
        n = k + 3
        for j in range(n):
            out.append((W / 2 + (j - (n - 1) / 2) * DX, TOP_Y + k * DY, k))
    return out


PINS = pins()
SLOT_X0 = W / 2 - NS * DX / 2
WALLS = [(W / 2 - 2.0 * DX, TOP_Y - DY, SLOT_X0 - 2, SLOT_Y + 5),
         (W / 2 + 2.0 * DX, TOP_Y - DY, SLOT_X0 + NS * DX + 2, SLOT_Y + 5)]


def simulate_drop(seed: int):
    """One ball from the hole to a slot. Returns (path[(t,x,y)], pin_hits[(t,idx,speed)], slot, t_land)."""
    rng = random.Random(seed)
    x, y = W / 2 + rng.uniform(-6, 6), HOLE_Y
    vx, vy = rng.uniform(-25, 25), 0.0
    dt = 1.0 / (FPS * 8)
    t = 0.0
    path, hits = [], []
    rows = {}
    for idx, (px, py, k) in enumerate(PINS):
        rows.setdefault(k, []).append((idx, px, py))
    last_hit = {}
    while t < 6.0:
        t += dt
        vy += G * dt
        if y > TOP_Y - 30:
            vx *= 1 - DRAG * dt
            vy *= 1 - DRAG * dt
        x += vx * dt
        y += vy * dt
        k0 = int(round((y - TOP_Y) / DY))
        for k in (k0 - 1, k0, k0 + 1):
            for idx, px, py in rows.get(k, []):
                dx, dy = x - px, y - py
                d = math.hypot(dx, dy)
                if d < R + PR and d > 1e-9:
                    nx, ny = dx / d, dy / d
                    x, y = px + nx * (R + PR), py + ny * (R + PR)
                    vn = vx * nx + vy * ny
                    if vn < 0:
                        vx -= (1 + REST) * vn * nx
                        vy -= (1 + REST) * vn * ny
                        if abs(nx) < 0.08:          # dead-centre hit: nudge, a ball never balances on a pin
                            vx += rng.choice((-1, 1)) * 40
                        if t - last_hit.get(idx, -1) > 0.06:
                            hits.append((t, idx, -vn))
                            last_hit[idx] = t
        # side walls along the pyramid edges (keep the ball on the board)
        for (ax, ay, bx, by) in WALLS:
            ex, ey = bx - ax, by - ay
            L = math.hypot(ex, ey)
            nx, ny = ey / L, -ex / L                     # normal pointing into the board
            if (W / 2 - ax) * nx + (TOP_Y + 400 - ay) * ny < 0:
                nx, ny = -nx, -ny
            dist = (x - ax) * nx + (y - ay) * ny
            if dist < R and ay <= y <= by:
                x += (R - dist) * nx
                y += (R - dist) * ny
                vn = vx * nx + vy * ny
                if vn < 0:
                    vx -= (1 + REST) * vn * nx
                    vy -= (1 + REST) * vn * ny
        if y > SLOT_Y:
            slot = int((x - SLOT_X0) // DX)
            if 0 <= slot < NS:
                path.append((t, x, SLOT_Y))
                return path, hits, slot, t
            return path, hits, None, t
        path.append((t, x, y))
    return path, hits, None, t


def library(n=6000, seed=0):
    rng = random.Random(seed)
    lib = {}
    for _ in range(n):
        s = rng.randrange(10 ** 9)
        p, h, slot, tl = simulate_drop(s)
        if slot is not None and 1.2 < tl < 2.3:
            lib.setdefault(slot, []).append((s, tl))
    return lib


def story(lib, total=15.0, seed=3):
    """Pick drops: start in the x0 middle, slowly climb, near miss, big hit as the last ball."""
    rng = random.Random(seed)
    wanted = [12, 9, 14, 6, 18, 2, None]      # slot indices: x0, x5, x6, x8, x7, x50 (near miss), then the biggest
    chosen, t = [], 0.0
    for want in wanted:
        if want is None:
            big = max((s for s in lib if lib[s]), key=lambda s: (MULTS[s], -abs(s - 11.5)))
            want = big
        cands = sorted(lib.get(want) or lib[min(lib, key=lambda s: abs(s - want))], key=lambda c: c[1])
        s, tl = rng.choice(cands[: max(1, len(cands) // 4)])     # quickest quarter -> snappy pacing
        if t + tl > total - 0.9:
            break
        chosen.append((t, s))
        t += tl + GAP_AFTER_LAND
    return chosen


class Plinko:
    def __init__(self, lib):
        self.drops = []
        for t0, s in story(lib):
            path, hits, slot, tl = simulate_drop(s)
            self.drops.append({"t0": t0, "path": path, "hits": hits, "slot": slot, "tl": tl})
        self.bg = dithered_bg((0.17, 0.30, 0.52), (0.06, 0.07, 0.22), cx=W * 0.3, cy=H * 0.25, radius=H)
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.ctx = cairo.Context(self.surface)
        self.pin_spr = self._pin_sprite()
        self.hit_list = sorted((d["t0"] + h[0], h[1]) for d in self.drops for h in d["hits"])

    def _pin_sprite(self):
        s = 24
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
        c = cairo.Context(surf)
        g = cairo.RadialGradient(s / 2 - 1.5, s / 2 - 1.5, 0.5, s / 2, s / 2, PR + 1)
        g.add_color_stop_rgb(0, 1, 1, 1)
        g.add_color_stop_rgb(0.7, 0.85, 0.88, 0.95)
        g.add_color_stop_rgb(1, 0.55, 0.6, 0.72)
        c.set_source_rgba(0, 0, 0, 0.35)
        c.arc(s / 2 + 1.5, s / 2 + 2.5, PR, 0, 2 * math.pi)
        c.fill()
        c.set_source(g)
        c.arc(s / 2, s / 2, PR + 0.5, 0, 2 * math.pi)
        c.fill()
        return surf

    @staticmethod
    def slot_color(m):
        if m == 0:
            return (0.42, 0.47, 0.58)
        k = {5: 0, 6: 1, 7: 2, 8: 3, 9: 4, 10: 5, 30: 6.5, 50: 8, 75: 9, 100: 10}[m] / 10
        return hsv(120 - 120 * k, 0.75, 0.95)          # green -> yellow -> red

    def text(self, s, x, y, size, rgba, weight=cairo.FONT_WEIGHT_BOLD):
        c = self.ctx
        c.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, weight)
        c.set_font_size(size)
        e = c.text_extents(s)
        c.move_to(x - e.width / 2 - e.x_bearing, y - e.height / 2 - e.y_bearing)
        c.set_source_rgba(*rgba)
        c.show_text(s)

    def state(self, t):
        score, last = 0, None
        for d in self.drops:
            if d["slot"] is not None and t >= d["t0"] + d["tl"]:
                score += MULTS[d["slot"]]
                last = d
        return score, last

    def render_frame(self, i):
        t = i / FPS
        c = self.ctx
        c.set_source_surface(self.bg, 0, 0)
        c.paint()
        # score panel
        score, last = self.state(t)
        pop = 0.0
        if last is not None:
            dtl = t - (last["t0"] + last["tl"])
            pop = max(0.0, 1 - dtl / 0.35) if MULTS[last["slot"]] > 0 else 0.0
        self.text("SCORE", W / 2, 270, 34, (1, 1, 1, 0.6), cairo.FONT_WEIGHT_NORMAL)
        self.text(f"{score}", W / 2, 345, 96 * (1 + 0.18 * pop), (1, 1, 1, 1))
        # hole
        g = cairo.RadialGradient(W / 2, HOLE_Y, 4, W / 2, HOLE_Y, 40)
        g.add_color_stop_rgb(0, 0.0, 0.02, 0.06)
        g.add_color_stop_rgb(0.75, 0.02, 0.05, 0.12)
        g.add_color_stop_rgba(1, 0.0, 0.0, 0.0, 0.0)
        c.set_source(g)
        c.arc(W / 2, HOLE_Y, 40, 0, 2 * math.pi)
        c.fill()
        # pins (+ glow when hit)
        lo = np.searchsorted([h[0] for h in self.hit_list], t - 0.25)
        glow = {}
        for th, idx in self.hit_list[lo:]:
            if th > t:
                break
            glow[idx] = max(glow.get(idx, 0), 1 - (t - th) / 0.25)
        for idx, (px, py, k) in enumerate(PINS):
            gk = glow.get(idx, 0)
            if gk:
                gg = cairo.RadialGradient(px, py, 1, px, py, 18)
                gg.add_color_stop_rgba(0, 1, 1, 0.85, 0.8 * gk)
                gg.add_color_stop_rgba(1, 1, 1, 0.6, 0)
                c.set_source(gg)
                c.arc(px, py, 18, 0, 2 * math.pi)
                c.fill()
            c.set_source_surface(self.pin_spr, px - 12, py - 12)
            c.paint()
        # slots
        for s, m in enumerate(MULTS):
            x = SLOT_X0 + s * DX + 2
            y = SLOT_Y
            bump = 0.0
            for d in self.drops:
                if d["slot"] == s:
                    q = t - (d["t0"] + d["tl"])
                    if 0 <= q < 0.4:
                        bump = max(bump, math.sin(math.pi * q / 0.4))
            col = self.slot_color(m)
            rrect(c, x, y + 10 * bump, DX - 4, SLOT_H, 7)
            c.set_source_rgb(*mix(col, (1, 1, 1), 0.35 * bump))
            c.fill()
            label = f"x{m}"
            self.text(label, x + (DX - 4) / 2, y + 10 * bump + SLOT_H / 2, 15 if m >= 100 else 17,
                      (0.08, 0.1, 0.16, 1))
            if bump > 0 and m > 0:                       # glow over the hit slot
                gg = cairo.RadialGradient(x + DX / 2, y, 2, x + DX / 2, y, 90)
                gg.add_color_stop_rgba(0, *col, 0.6 * bump)
                gg.add_color_stop_rgba(1, *col, 0)
                c.set_source(gg)
                c.arc(x + DX / 2, y, 90, 0, 2 * math.pi)
                c.fill()
        # floating "+x" labels
        for d in self.drops:
            if d["slot"] is None:
                continue
            q = t - (d["t0"] + d["tl"])
            if 0 <= q < 1.0:
                m = MULTS[d["slot"]]
                x = SLOT_X0 + d["slot"] * DX + DX / 2
                al = 1 - ease(q)
                size = 40 + min(m, 100) * 0.5
                self.text(f"+{m}" if m else "0", x, SLOT_Y - 30 - 120 * ease_out(q), size,
                          (*mix(self.slot_color(m), (1, 1, 1), 0.3), al))
        # active ball
        for d in self.drops:
            q = t - d["t0"]
            if 0 <= q < d["tl"]:
                p = d["path"]
                k = min(len(p) - 1, int(q * FPS * 8))
                _, bx, by = p[k]
                appear = min(1.0, q / 0.12)
                rr = R * (0.4 + 0.6 * appear)
                for j in range(1, 6):                   # short motion trail
                    _, tx, ty = p[max(0, k - j * 3)]
                    c.set_source_rgba(1, 0.85, 0.4, 0.12 * (6 - j) / 5)
                    c.arc(tx, ty, rr * (1 - j * 0.12), 0, 2 * math.pi)
                    c.fill()
                gb = cairo.RadialGradient(bx - 3, by - 3, 1, bx, by, rr)
                gb.add_color_stop_rgb(0, 1, 1, 0.9)
                gb.add_color_stop_rgb(0.5, 1, 0.78, 0.25)
                gb.add_color_stop_rgb(1, 0.85, 0.45, 0.05)
                c.set_source(gb)
                c.arc(bx, by, rr, 0, 2 * math.pi)
                c.fill()
        self.surface.flush()
        return bytes(self.surface.get_data())

    def soundtrack(self):
        m = Mixer()
        rng = m.rng
        for d in self.drops:
            for th, idx, sp in d["hits"]:
                k = PINS[idx][2]
                m.put(glass_tick(penta_hz(k // 2, 72)), d["t0"] + th, min(0.35, 0.08 + sp / 2500))
            if d["slot"] is None:
                continue
            tl = d["t0"] + d["tl"]
            mult = MULTS[d["slot"]]
            if mult == 0:
                m.put(thunk(90, 0.25, rng), tl, 0.5)
            elif mult <= 10:
                m.put(bell(penta_hz(mult - 3, 67), 1.2), tl, 0.4)
                m.put(tick(3000, rng), tl, 0.2)
            else:                                           # big win: rising arpeggio + coin sparkle
                for j, semi in enumerate([0, 4, 7, 12, 16, 19, 24]):
                    m.put(bell(440 * 2 ** ((67 + semi - 69) / 12), 1.8), tl + j * 0.06, 0.35)
                for j in range(14):
                    m.put(glass_tick(2000 + 1500 * rng.random()), tl + 0.2 + j * 0.045, 0.15)
        return m


def render(out_path, lib=None):
    v = Plinko(lib or library())
    return encode(v.render_frame, v.soundtrack(), out_path)


def configure(dx=None, dy=None, top_y=None, hole_y=None, slot_h=None):
    """Re-layout the board (e.g. to keep it inside the TikTok safe zone)."""
    global DX, DY, TOP_Y, HOLE_Y, SLOT_H, SLOT_Y, PINS, SLOT_X0, WALLS
    DX = dx or DX
    DY = dy or DY
    TOP_Y = top_y or TOP_Y
    HOLE_Y = hole_y or HOLE_Y
    SLOT_H = slot_h or SLOT_H
    SLOT_Y = TOP_Y + ROWS * DY + 22
    PINS = pins()
    SLOT_X0 = W / 2 - NS * DX / 2
    WALLS = [(W / 2 - 2.0 * DX, TOP_Y - DY, SLOT_X0 - 2, SLOT_Y + 5),
             (W / 2 + 2.0 * DX, TOP_Y - DY, SLOT_X0 + NS * DX + 2, SLOT_Y + 5)]
