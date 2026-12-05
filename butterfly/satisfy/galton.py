"""Testvideo 02 - MESMERIZING PHYSICS: "Galton Board".

450 glass marbles pour from a hopper through a pyramid of 104 steel pins and pile
up in 14 bins. No animation tricks: a real impulse-based rigid-ball simulation
(gravity, marble-marble + marble-pin + marble-wall contacts, restitution,
friction). The binomial bell curve appears on its own - then a glowing curve
traces it, the bin floor opens, the marbles drain away and a refilled hopper
slides in: the last frame is the first frame (seamless loop).
"""
from __future__ import annotations

import math

import cairo
import numpy as np
from scipy.spatial import cKDTree

from .common import (FPS, H, N_FRAMES, W, Mixer, bell, dithered_bg, ease, ease_out, encode, glass_tick, hsv,
                     mix, penta_hz, thunk, tick, whoosh)

R = 5.5                 # marble radius (px)
PR = 4.5                # pin radius
N_BALLS = 900
G = 2600.0              # px/s^2
SUB = 8                 # physics substeps per frame -> 480 Hz
T0 = 1.25               # video t=0 shows sim time T0 (marbles already raining through the pins = hook)
DRAIN_T = 13.15         # video time: bin floor opens
REFILL_T = 13.45        # refilled hopper slides in
CLOSE_T = 14.0          # floor and dividers close again
NEW_T = 15.0 - T0       # new run plays sim 0..T0 at the end -> seamless loop
PIN_Y0, PIN_DY, PIN_DX, PIN_ROWS = 610.0, 40.0, 40.0, 16
FLOOR_Y, BIN_TOP = 1790.0, PIN_Y0 + PIN_ROWS * PIN_DY - 10
LEFT, RIGHT = W / 2 - (PIN_ROWS + 1) * PIN_DX / 2, W / 2 + (PIN_ROWS + 1) * PIN_DX / 2
PIN_E = 0.25
BOARD_DRAG = 7.0        # 1/s -> terminal speed G/drag ~ 370 px/s, like a ball rolling on a tilted board
FUNNEL = 16.0           # half opening of the hopper (Beverloo: flow ~ (D - 1.5 d)^1.5)


def geometry():
    pins = []
    for k in range(PIN_ROWS):
        n = k + 3
        for j in range(n):
            pins.append((W / 2 + (j - (n - 1) / 2) * PIN_DX, PIN_Y0 + k * PIN_DY, k))
    last_n = PIN_ROWS + 2
    xs = [W / 2 + (j - (last_n - 1) / 2) * PIN_DX for j in range(last_n)]
    segs = [  # hopper funnel, side walls, bin dividers
        (130, 250, W / 2 - FUNNEL, 560), (950, 250, W / 2 + FUNNEL, 560),
        (130, 60, 130, 250), (950, 60, 950, 250),
        (LEFT, 600, LEFT, FLOOR_Y), (RIGHT, 600, RIGHT, FLOOR_Y),
    ]
    dividers = [(x, BIN_TOP, x, FLOOR_Y) for x in xs]
    floor = (LEFT, FLOOR_Y, RIGHT, FLOOR_Y)
    return np.array(pins, float), segs, dividers, floor, xs


def seg_contacts(p, segs):
    """Closest points of all balls to all segments -> (ball idx, normal, penetration)."""
    S = np.array(segs, float)
    a, b = S[:, :2], S[:, 2:]
    ab = b - a
    L = (ab ** 2).sum(1)
    ap = p[:, None, :] - a[None]
    t = np.clip((ap * ab[None]).sum(2) / L[None], 0, 1)
    q = a[None] + t[..., None] * ab[None]
    d = p[:, None, :] - q
    dist = np.sqrt((d ** 2).sum(2)) + 1e-9
    bi, si = np.nonzero(dist < R + 2.5)
    n = d[bi, si] / dist[bi, si, None]
    pen = R + 2.5 - dist[bi, si]
    return bi, n, pen


def simulate():
    pins, segs, dividers, floor, xs = geometry()
    rng = np.random.default_rng(4)
    # pack marbles into the hopper (hex grid inside the trapezoid), coloured in layers
    pts = []
    y = 520.0
    row = 0
    while len(pts) < N_BALLS:
        half = 40 + (520 - y) * (410 / 310) * 1.0 - R
        x = W / 2 - half + (row % 2) * R
        while x <= W / 2 + half and len(pts) < N_BALLS:
            pts.append((x + rng.uniform(-0.5, 0.5), y))
            x += 2 * R + 0.6
        y -= 2 * R * 0.88
        row += 1
    p = np.array(pts, float)
    v = np.zeros_like(p)
    layer = (np.argsort(np.argsort(-p[:, 1])) * 6 // N_BALLS).astype(int)  # 6 colour bands bottom->top
    pin_tree = cKDTree(pins[:, :2])
    dt = 1.0 / (FPS * SUB)
    total = int((T0 + DRAIN_T + 1.9) * FPS)
    frames, pin_hits, land_hits = [], [], []
    floor_open_at = DRAIN_T + T0
    for fi in range(total):
        tf = fi / FPS
        for s in range(SUB):
            tau = tf + s * dt
            v[:, 1] += G * dt
            v *= (1 - 0.15 * dt)
            hop = p[:, 1] < 570                       # gentle hopper vibration: no arching / jamming
            v[hop] += rng.normal(0, 5, (hop.sum(), 2))
            board = (p[:, 1] > PIN_Y0 - 30) & (p[:, 1] < BIN_TOP)   # tilted-board rolling resistance
            v[board] *= (1 - BOARD_DRAG * dt)
            slow = (p[:, 1] > 600) & (p[:, 1] < BIN_TOP) & ((v ** 2).sum(1) < 400)
            v[slow, 0] += rng.choice([-1, 1], slow.sum()) * 12   # never balance on top of a pin
            p += v * dt
            # marble <-> marble
            tree = cKDTree(p)
            pr = tree.query_pairs(2 * R, output_type="ndarray")
            if len(pr):
                i, j = pr[:, 0], pr[:, 1]
                d = p[j] - p[i]
                dist = np.sqrt((d ** 2).sum(1)) + 1e-9
                n = d / dist[:, None]
                corr = (2 * R - dist)[:, None] * n * 0.5 * 0.9
                np.add.at(p, i, -corr)
                np.add.at(p, j, corr)
                vn = ((v[j] - v[i]) * n).sum(1)
                app = vn < 0
                imp = (-(1 + 0.25) * vn[app] / 2)[:, None] * n[app]
                np.add.at(v, i[app], -imp)
                np.add.at(v, j[app], imp)
                if s == 0:
                    fast = (vn < -260) & (p[i, 1] > BIN_TOP)
                    for k in np.nonzero(fast)[0][:4]:
                        land_hits.append((tau, float(-vn[k]), float(p[i[k], 0])))
            # marble <-> pin
            near = pin_tree.query_ball_point(p, R + PR)
            for bi, lst in enumerate(near):
                for pj in lst:
                    d = p[bi] - pins[pj, :2]
                    dist = math.hypot(d[0], d[1]) + 1e-9
                    n = d / dist
                    p[bi] += n * (R + PR - dist)
                    vn = v[bi] @ n
                    if vn < 0:
                        v[bi] -= (1 + PIN_E) * vn * n
                        v[bi] -= 0.05 * (v[bi] - (v[bi] @ n) * n)   # a little friction
                        if -vn > 140:
                            pin_hits.append((tau, int(pj), float(-vn)))
            # marble <-> walls / dividers / floor (floor + dividers vanish when the drain opens)
            walls = segs + ([] if tau >= floor_open_at else dividers + [floor])
            bi, n, pen = seg_contacts(p, walls)
            if len(bi):
                np.add.at(p, bi, n * pen[:, None])
                vn = (v[bi] * n).sum(1)
                app = vn < 0
                np.add.at(v, bi[app], -((1 + 0.2) * vn[app])[:, None] * n[app])
            # settled marbles in the bins: strong rolling friction so the curve stays crisp
            inb = (p[:, 1] > BIN_TOP) & (tau < floor_open_at)
            v[inb] *= (1 - 6.0 * dt)
        frames.append(p.copy())
    return {"frames": frames, "pins": pins, "segs": segs, "dividers": dividers, "floor": floor, "xs": xs,
            "layer": layer, "pin_hits": pin_hits, "land_hits": land_hits}


PALETTE = [hsv(h, 0.78, 0.98) for h in (350, 22, 45, 165, 200, 270)]


class Galton:
    def __init__(self, sim):
        self.s = sim
        self.bg = dithered_bg((0.06, 0.13, 0.17), (0.0, 0.015, 0.03), cy=H * 0.5)
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.ctx = cairo.Context(self.surface)
        self.sprites = [self._marble_sprite(c) for c in PALETTE]
        self.pin_sprite = self._pin_sprite()
        hits = sorted(sim["pin_hits"])
        self.hit_t = np.array([h[0] for h in hits])
        self.hit_pin = np.array([h[1] for h in hits])
        # bell curve from the actual pile just before the drain
        fin = sim["frames"][int((DRAIN_T + T0 - 0.2) * FPS)]
        xs = sim["xs"]
        counts = np.array([((fin[:, 0] > xs[k]) & (fin[:, 0] < xs[k + 1]) & (fin[:, 1] > BIN_TOP)).sum()
                           for k in range(len(xs) - 1)])
        self.counts = counts
        tops = []
        for k in range(len(xs) - 1):
            sel = (fin[:, 0] > xs[k]) & (fin[:, 0] < xs[k + 1]) & (fin[:, 1] > BIN_TOP)
            tops.append(fin[sel, 1].min() - R if sel.any() else FLOOR_Y)
        self.tops = tops

    def _marble_sprite(self, col):
        s = int(2 * R + 12)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s * 4, s * 4)
        c = cairo.Context(surf)
        c.scale(4, 4)  # supersampled sprite, drawn at 1/4 scale -> smooth edges
        cx = cy = s / 2
        c.set_source_rgba(0, 0, 0, 0.35)
        c.arc(cx + 1.8, cy + 2.6, R * 1.02, 0, 2 * math.pi)
        c.fill()
        g = cairo.RadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.1, cx, cy, R)
        g.add_color_stop_rgb(0, *mix(col, (1, 1, 1), 0.55))
        g.add_color_stop_rgb(0.45, *col)
        g.add_color_stop_rgb(1, *mix(col, (0, 0, 0), 0.45))
        c.set_source(g)
        c.arc(cx, cy, R, 0, 2 * math.pi)
        c.fill()
        c.set_source_rgba(1, 1, 1, 0.85)
        c.arc(cx - R * 0.38, cy - R * 0.42, R * 0.22, 0, 2 * math.pi)
        c.fill()
        c.set_source_rgba(1, 1, 1, 0.25)                    # glass rim light
        c.arc(cx + R * 0.35, cy + R * 0.45, R * 0.35, 0, 2 * math.pi)
        c.fill()
        small = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
        cs = cairo.Context(small)
        cs.scale(0.25, 0.25)
        cs.set_source_surface(surf, 0, 0)
        cs.get_source().set_filter(cairo.FILTER_GOOD)
        cs.paint()
        return small

    def _pin_sprite(self):
        s = int(2 * PR + 10)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
        c = cairo.Context(surf)
        cx = cy = s / 2
        c.set_source_rgba(0, 0, 0, 0.4)
        c.arc(cx + 1.5, cy + 2, PR, 0, 2 * math.pi)
        c.fill()
        g = cairo.RadialGradient(cx - 2, cy - 2, 0.5, cx, cy, PR)
        g.add_color_stop_rgb(0, 1, 1, 1)
        g.add_color_stop_rgb(0.5, 0.72, 0.75, 0.8)
        g.add_color_stop_rgb(1, 0.3, 0.33, 0.38)
        c.set_source(g)
        c.arc(cx, cy, PR, 0, 2 * math.pi)
        c.fill()
        return surf

    def draw_static(self, t, drain_k):
        c = self.ctx
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for (x1, y1, x2, y2) in self.s["segs"]:
            self.metal_line(x1, y1, x2, y2)
        for (x1, y1, x2, y2) in self.s["dividers"]:   # dividers slide down into the floor when draining
            dy = (FLOOR_Y - BIN_TOP + 40) * drain_k
            self.metal_line(x1, y1 + dy, x2, min(FLOOR_Y + 40, y2 + dy))
        fx1, fy, fx2, _ = self.s["floor"]
        if drain_k < 1:                                 # floor splits in the middle and swings open
            half = (fx2 - fx1) / 2
            a = drain_k * math.pi / 2
            self.metal_line(fx1, fy, fx1 + half * math.cos(a), fy + half * math.sin(a))
            self.metal_line(fx2, fy, fx2 - half * math.cos(a), fy + half * math.sin(a))

    def metal_line(self, x1, y1, x2, y2):
        c = self.ctx
        for wdt, rgba in ((9, (0, 0, 0, 0.35)), (6, (0.55, 0.6, 0.66, 1)), (2, (0.92, 0.94, 0.97, 0.9))):
            c.new_path()
            c.move_to(x1 + (1.5 if wdt == 9 else 0), y1 + (2.5 if wdt == 9 else 0))
            c.line_to(x2 + (1.5 if wdt == 9 else 0), y2 + (2.5 if wdt == 9 else 0))
            c.set_line_width(wdt)
            c.set_source_rgba(*rgba)
            c.stroke()

    def draw_pins(self, tau_list):
        c = self.ctx
        pins = self.s["pins"]
        glow = np.zeros(len(pins))
        for tau in tau_list:
            lo, hi = np.searchsorted(self.hit_t, [tau - 0.22, tau])
            for k in range(lo, hi):
                glow[self.hit_pin[k]] = max(glow[self.hit_pin[k]], 1 - (tau - self.hit_t[k]) / 0.22)
        for k, (x, y, _) in enumerate(pins):
            if glow[k] > 0:
                g = cairo.RadialGradient(x, y, 1, x, y, PR * 4)
                g.add_color_stop_rgba(0, 1, 0.93, 0.75, 0.75 * glow[k])
                g.add_color_stop_rgba(1, 1, 0.8, 0.5, 0)
                c.set_source(g)
                c.arc(x, y, PR * 4, 0, 2 * math.pi)
                c.fill()
            c.set_source_surface(self.pin_sprite, x - PR - 5, y - PR - 5)
            c.paint()

    def draw_marbles(self, pos, dy=0.0):
        c = self.ctx
        off = R + 6
        lay = self.s["layer"]
        for k in range(len(pos)):
            x, y = pos[k, 0], pos[k, 1] + dy
            if -20 < y < H + 20:
                c.set_source_surface(self.sprites[lay[k]], x - off, y - off)
                c.paint()

    def draw_curve(self, t):
        """Glowing Gaussian traced over the real pile, left to right."""
        k = ease((t - 10.9) / 1.0)
        if k <= 0 or t >= DRAIN_T + 0.3:
            return
        fade = 1 - ease((t - DRAIN_T) / 0.3)
        xs = self.s["xs"]
        mids = [(xs[i] + xs[i + 1]) / 2 for i in range(len(xs) - 1)]
        n = len(mids)
        peak = min(self.tops)
        mu = (n - 1) / 2
        sd = math.sqrt(PIN_ROWS + 1) / 2
        c = self.ctx
        c.new_path()
        steps = 120
        for s_ in range(int(steps * k) + 1):
            u = s_ / steps
            x = mids[0] + (mids[-1] - mids[0]) * u
            idx = u * (n - 1)
            g = math.exp(-0.5 * ((idx - mu) / sd) ** 2)
            y = FLOOR_Y - (FLOOR_Y - peak + 4) * g - 6
            (c.move_to if s_ == 0 else c.line_to)(x, y)
        for wdt, al in ((16, 0.18), (8, 0.35), (3.5, 1.0)):
            c.set_line_width(wdt)
            c.set_source_rgba(1, 0.95, 0.8, al * fade)
            c.stroke_preserve()
        c.new_path()

    def render_frame(self, i):
        t = i / FPS
        c = self.ctx
        c.set_source_surface(self.bg, 0, 0)
        c.paint()
        frames = self.s["frames"]
        # floor + dividers open, the marbles fall out, then everything closes again (loop)
        drain_k = ease((t - DRAIN_T) / 0.35) - ease((t - CLOSE_T) / 0.45) if t >= DRAIN_T else 0.0
        self.draw_static(t, drain_k)
        taus = []
        if t < NEW_T:
            taus.append(t + T0)
        tau_new = t - NEW_T
        if tau_new >= 0:
            taus.append(tau_new)
        self.draw_pins(taus)
        # main run (keeps falling out of the frame after the drain)
        fi = min(len(frames) - 1, int(round((t + T0) * FPS)))
        if t < 14.9:
            pos = frames[fi]
            if t >= REFILL_T:   # only marbles below the hopper remain from the old run
                pos = pos[pos[:, 1] > 600]
            self.draw_marbles(pos)
        # refilled hopper slides in from above, then the new run starts exactly at sim time 0
        if t >= REFILL_T:
            if tau_new < 0:
                k = ease_out((t - REFILL_T) / (NEW_T - REFILL_T))
                self.draw_marbles(frames[0], dy=-650 * (1 - k))
            else:
                self.draw_marbles(frames[min(len(frames) - 1, int(round(tau_new * FPS)))])
        self.draw_curve(t)
        self.surface.flush()
        return bytes(self.surface.get_data())

    def soundtrack(self):
        m = Mixer()
        rng = m.rng
        pins = self.s["pins"]

        def vt_of(tau, new=False):
            return tau + NEW_T if new else tau - T0

        buckets = {}
        for tau, pj, sp in self.s["pin_hits"]:
            for new in (False, True):
                if (not new and tau < T0) or (new and tau >= T0) or (not new and tau - T0 >= REFILL_T):
                    continue
                t = vt_of(tau, new)
                b = int(t * 100)
                if buckets.get(b, 0) >= 2:                  # max 2 plinks per 10 ms -> crisp, not mushy
                    continue
                buckets[b] = buckets.get(b, 0) + 1
                x, _, row = pins[pj]
                step = int(round((x - LEFT) / (RIGHT - LEFT) * 9))   # left = low, right = high
                m.put(glass_tick(penta_hz(step, 72)), t, min(0.5, 0.06 + sp / 2500))
        for tau, sp, x in self.s["land_hits"]:
            t = tau - T0
            if 0 <= t < DRAIN_T:
                m.put(tick(900 + 400 * rng.random(), rng, 0.6), t, min(0.25, sp / 3000))
        for j, semi in enumerate([0, 4, 7, 11, 14, 19]):          # the curve appears: warm chord
            m.put(bell(440 * 2 ** ((55 + semi - 69) / 12), 2.4), 10.9 + j * 0.16, 0.22)
        m.put(thunk(110), DRAIN_T + 0.05, 0.6)                    # floor opens
        m.put(whoosh(1.0, 150, 1500, rng), DRAIN_T + 0.1, 0.35)   # marbles rush out
        m.put(whoosh(0.4, 400, 3000, rng), REFILL_T, 0.18)        # hopper slides in
        m.put(tick(700, rng, 0.8), CLOSE_T + 0.45, 0.4)               # floor clicks shut
        m.put(thunk(160, 0.25, rng), NEW_T - 0.02, 0.35)          # ... and lands
        return m


def render(out_path):
    sim = simulate()
    v = Galton(sim)
    return encode(v.render_frame, v.soundtrack(), out_path)
