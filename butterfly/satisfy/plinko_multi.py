"""Plinko CHAIN REACTION (2026-12-05).

Slot values = balls ADDED to the queue. Start with 3 balls. The first balls land
in the 0/1 middle - the queue shrinks to 1 ("is it over?") - small wins keep it
alive, the release gets faster as the queue grows, and an x100 hit near the end
turns into a rain of 100 neon balls.

Every ball is an independent real physics drop (balls pass through each other like
in Plinko games), picked from a library of simulated drops: scripted outcomes for
the build-up, the natural distribution after the big hit.
"""
from __future__ import annotations

import math
import random

import cairo
import numpy as np

from . import plinko as P
from .common import FPS, H, SR, W, Mixer, _t, bell, ease, ease_out, glass_tick, hsv, mix, penta_hz, rrect, thunk, tick, whoosh
from .common import _KEEP, encode as _encode_15

P.G, P.DRAG, P.REST = 3800.0, 1.4, 0.22          # slower fall (~3.3 s per ball)
VALUES = [100, 50, 25, 15, 10, 5, 3, 2, 1, 1, 0, 0, 0, 0, 1, 1, 2, 3, 5, 10, 15, 25, 50, 100]
NEON = [hsv(h, 0.85, 1.0) for h in (320, 185, 95, 55, 275, 15)]   # pink cyan lime yellow violet orange
DURATION = 43.0
LABEL = "BALLS LEFT"
T_OFFSET = 0.0         # sim time shown in the first frame (cut-in start)
STARS = 260
PORTAL = (0.6, 0.3, 1.0)
PIN_GLOW = (1.0, 0.5, 1.0)
PIN_HALO = (0.6, 0.9, 1.0)
COUNTER_Y = 330
DANGER = True
START_BALLS = 3
# scripted build-up (values); after these the big x100 comes, then the natural distribution
SCRIPT = [0, 1, 0, 1, 0, 2, 0, 1, 0, 3, 0, 1, 0, 1, 5, 0, 2, 1, 0, 10, 1, 0, 2, 0, 3, 1, 0, 15, 0, 1, 2, 0, 5,
          1, 0, 3, 0, 25, 1, 0, 2, 0, 1]
BIG_AFTER = 29.0                                   # the first ball released after this second hits x100


def library(n=5000, seed=1):
    rng = random.Random(seed)
    lib = {}
    for _ in range(n):
        s = rng.randrange(10 ** 9)
        path, hits, slot, tl = P.simulate_drop(s)
        if slot is not None and 2.2 < tl < 4.6:
            lib.setdefault(slot, []).append((s, tl))
    return lib


def target_queue(t):
    """Tension curve for the balls left: hover at 1-2 (could end!), then grow, x100 at BIG_AFTER."""
    if t < 11:
        return 1.5
    if t < 19:
        return 1.5 + (t - 11) / 8 * 4.5
    return 6 + (t - 19) / (BIG_AFTER - 19) * 16


def steer(t, queue, in_flight, rng):
    pending = sum(v for _, v in in_flight)
    land = t + 3.3
    proj = queue - 1 + pending                  # balls left once this one is released
    allowed = [0, 1, 2] if t < 11 else [0, 1, 2, 3, 5] if t < 19 else [0, 1, 2, 3, 5, 10, 15, 25]
    if proj == 0:                               # this ball is the last hope -> must keep the game alive
        allowed = [v for v in allowed if v >= 1]
    need = target_queue(land) - proj
    best = sorted(allowed, key=lambda v: (abs(v - need) + rng.uniform(0, 0.9)))
    return best[0]


def plan(lib, seed=5):
    """Event timeline: (release_t, seed, slot). Release rule: while <= 2 balls are left the board must
    be empty (one ball at a time, slow); otherwise the interval shrinks with the queue size."""
    rng = random.Random(seed)
    natural = [(slot, c) for slot, cs in lib.items() for c in cs]
    queue, t, in_flight = START_BALLS, 0.0, []     # in_flight: land times
    script = list(SCRIPT)
    big_done = False
    releases, landings = [], []                     # (t, value)
    last_release = -10.0
    while t < DURATION:
        # landings due
        for lt, val in sorted([x for x in in_flight if x[0] <= t]):
            queue += val
            landings.append((lt, val))
        in_flight = [x for x in in_flight if x[0] > t]
        if queue > 0:
            busy = len(in_flight) > 0
            interval = 1.25 / math.sqrt(queue) if queue > 2 else None
            ok = (not busy) if interval is None else (t - last_release >= max(0.07, interval))
            if not busy and interval is None and t - last_release < 0.35:
                ok = False
            if ok:
                if not big_done and t >= BIG_AFTER:
                    want_val, big_done = 100, True
                elif not big_done:
                    want_val = steer(t, queue, in_flight, rng)
                else:
                    want_val = None
                if want_val is None:                # natural physics outcome
                    slot, (s, tl) = rng.choice(natural)
                else:
                    slots = [k for k, v in enumerate(VALUES) if v == want_val and lib.get(k)]
                    slot = rng.choice(slots)
                    s, tl = rng.choice(lib[slot])
                releases.append((t, s, slot, tl))
                in_flight.append((t + tl, VALUES[slot]))
                queue -= 1
                last_release = t
        t += 1.0 / FPS
    return releases


class Chain:
    def __init__(self, lib):
        self.rel = plan(lib)
        self.balls = []
        rng = random.Random(9)
        for k, (t0, s, slot, tl) in enumerate(self.rel):
            path, hits, slot2, tl2 = P.simulate_drop(s)
            self.balls.append({"t0": t0, "path": path, "hits": hits, "slot": slot2, "tl": tl2,
                               "col": NEON[k % len(NEON)] if k else NEON[0]})
        self.events = sorted((b["t0"] + b["tl"], VALUES[b["slot"]], b["slot"]) for b in self.balls)
        self.bg = self._galaxy()
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.ctx = cairo.Context(self.surface)
        self.pin_spr = self._pin_sprite()
        self.ball_spr = {c: self._ball_sprite(c) for c in NEON}
        self.hits = sorted((b["t0"] + h[0], h[1]) for b in self.balls for h in b["hits"])
        self.hit_t = np.array([h[0] for h in self.hits])
        rs = np.random.default_rng(3)
        self.stars = [(rs.uniform(0, W), rs.uniform(0, H), rs.uniform(0.5, 2.2), rs.uniform(0, 6.3), rs.uniform(0.6, 2.0))
                      for _ in range(STARS)]

    # -------------------------------------------------------------- assets
    def _galaxy(self):
        """Deep space: near-black base, soft violet/blue/magenta nebula from blurred noise, dithered."""
        rng = np.random.default_rng(11)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        img = np.zeros((H, W, 3), np.float32) + np.array([0.012, 0.010, 0.030])
        def noise(scale, seed):
            r = np.random.default_rng(seed)
            small = r.random((H // scale + 2, W // scale + 2)).astype(np.float32)
            from scipy.ndimage import zoom, gaussian_filter
            big = zoom(gaussian_filter(small, 1.2), scale, order=3)[:H, :W]
            return (big - big.min()) / (big.max() - big.min() + 1e-9)
        n = 0.55 * noise(160, 1) + 0.3 * noise(60, 2) + 0.15 * noise(20, 3)
        band = np.exp(-(((xx - W * 0.5) * 0.6 + (yy - H * 0.45) * 0.8) / 520.0) ** 2)   # diagonal milky band
        cloud = np.clip(n - 0.35, 0, 1) ** 1.6 * (0.35 + 0.9 * band)
        for col, cx, cy, rad, w in (((0.45, 0.12, 0.75), 300, 600, 650, 1.0), ((0.10, 0.35, 0.85), 820, 1250, 700, 0.9),
                                    ((0.85, 0.15, 0.55), 640, 300, 500, 0.6)):
            g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * rad ** 2))
            img += (cloud * g * w)[..., None] * np.array(col, np.float32) * 0.42
        img = img * 255 + rng.uniform(-1, 1, img.shape) + rng.uniform(-1, 1, img.shape)
        rgb = np.clip(np.round(img), 0, 255).astype(np.uint8)
        bgra = np.empty((H, W, 4), np.uint8)
        bgra[..., 0], bgra[..., 1], bgra[..., 2], bgra[..., 3] = rgb[..., 2], rgb[..., 1], rgb[..., 0], 255
        buf = bytearray(bgra.tobytes())
        _KEEP.append(buf)
        return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, W, H, W * 4)

    def _pin_sprite(self):
        s = 30
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
        c = cairo.Context(surf)
        g = cairo.RadialGradient(s / 2, s / 2, 1, s / 2, s / 2, s / 2)
        g.add_color_stop_rgba(0, *PIN_HALO, 0.55)
        g.add_color_stop_rgba(1, *PIN_HALO, 0)
        c.set_source(g)
        c.paint()
        c.set_source_rgb(0.92, 0.97, 1)
        c.arc(s / 2, s / 2, P.PR, 0, 2 * math.pi)
        c.fill()
        return surf

    def _ball_sprite(self, col):
        s = 64
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
        c = cairo.Context(surf)
        g = cairo.RadialGradient(s / 2, s / 2, P.R * 0.6, s / 2, s / 2, s / 2)
        g.add_color_stop_rgba(0, *col, 0.65)
        g.add_color_stop_rgba(1, *col, 0)
        c.set_source(g)
        c.paint()
        gb = cairo.RadialGradient(s / 2 - 3, s / 2 - 3, 1, s / 2, s / 2, P.R)
        gb.add_color_stop_rgb(0, 1, 1, 1)
        gb.add_color_stop_rgb(0.45, *mix(col, (1, 1, 1), 0.35))
        gb.add_color_stop_rgb(1, *col)
        c.set_source(gb)
        c.arc(s / 2, s / 2, P.R, 0, 2 * math.pi)
        c.fill()
        return surf

    # -------------------------------------------------------------- helpers
    def text(self, s, x, y, size, rgba, weight=cairo.FONT_WEIGHT_BOLD, glow=None):
        c = self.ctx
        c.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, weight)
        c.set_font_size(size)
        e = c.text_extents(s)
        px, py = x - e.width / 2 - e.x_bearing, y - e.height / 2 - e.y_bearing
        if glow:
            for off, al in ((6, 0.10), (3, 0.18)):
                for dx, dy in ((off, 0), (-off, 0), (0, off), (0, -off)):
                    c.move_to(px + dx, py + dy)
                    c.set_source_rgba(*glow, al)
                    c.show_text(s)
        c.move_to(px, py)
        c.set_source_rgba(*rgba)
        c.show_text(s)

    @staticmethod
    def slot_col(v):
        return {0: hsv(250, 0.35, 0.55), 1: hsv(200, 0.8, 1), 2: hsv(185, 0.85, 1), 3: hsv(160, 0.85, 1),
                5: hsv(110, 0.85, 1), 10: hsv(60, 0.9, 1), 15: hsv(40, 0.9, 1), 25: hsv(20, 0.9, 1),
                50: hsv(330, 0.85, 1), 100: hsv(300, 0.8, 1)}[v]

    def counts(self, t):
        q = START_BALLS
        for b in self.balls:
            if b["t0"] <= t:
                q -= 1
        won = 0
        for lt, v, s in self.events:
            if lt <= t:
                q += v
                won += v
        return q, won

    # -------------------------------------------------------------- frame
    def render_frame(self, i):
        t = i / FPS + T_OFFSET
        c = self.ctx
        c.set_source_surface(self.bg, 0, 0)
        c.paint()
        for x, y, r, ph, sp in self.stars:                  # twinkling stars
            a = 0.35 + 0.35 * math.sin(ph + t * sp)
            c.set_source_rgba(1, 1, 1, a)
            c.arc(x, y, r, 0, 2 * math.pi)
            c.fill()
        q, won = self.counts(t)
        # last landing for counter pop + colour
        recent = [(lt, v) for lt, v, s in self.events if lt <= t and t - lt < 0.4 and v > 0]
        pop = max([1 - (t - lt) / 0.4 for lt, v in recent], default=0)
        big = max([v for lt, v in recent], default=0)
        col = self.slot_col(big) if big else (0.75, 0.9, 1)
        danger = DANGER and q <= 1 and t < 20
        self.text(LABEL, W / 2, COUNTER_Y - 85, 32, (1, 1, 1, 0.55), cairo.FONT_WEIGHT_NORMAL)
        numcol = (1, 0.35, 0.45) if danger else (1, 1, 1)
        self.text(f"{q}", W / 2, COUNTER_Y, 110 * (1 + 0.15 * pop), (*numcol, 1), glow=col if pop else (0.4, 0.6, 1))
        # hole (glowing portal)
        hole_y = P.HOLE_Y
        g = cairo.RadialGradient(W / 2, hole_y, 10, W / 2, hole_y, 70)
        g.add_color_stop_rgba(0, 0, 0, 0, 1)
        g.add_color_stop_rgba(0.5, 0.05, 0.02, 0.12, 1)
        g.add_color_stop_rgba(0.62, *PORTAL, 0.7)
        g.add_color_stop_rgba(1, *PORTAL, 0)
        c.set_source(g)
        c.arc(W / 2, hole_y, 70, 0, 2 * math.pi)
        c.fill()
        # pins
        lo = np.searchsorted(self.hit_t, t - 0.25)
        hi = np.searchsorted(self.hit_t, t)
        glow = {}
        for k in range(lo, hi):
            th, idx = self.hits[k]
            glow[idx] = max(glow.get(idx, 0), 1 - (t - th) / 0.25)
        for idx, (px, py, k) in enumerate(P.PINS):
            gk = glow.get(idx, 0)
            if gk:
                gg = cairo.RadialGradient(px, py, 1, px, py, 22)
                gg.add_color_stop_rgba(0, *PIN_GLOW, 0.9 * gk)
                gg.add_color_stop_rgba(1, *PIN_GLOW, 0)
                c.set_source(gg)
                c.arc(px, py, 22, 0, 2 * math.pi)
                c.fill()
            c.set_source_surface(self.pin_spr, px - 15, py - 15)
            c.paint()
        # slots: neon outlined boxes
        for s, v in enumerate(VALUES):
            x = P.SLOT_X0 + s * P.DX + 2
            y = P.SLOT_Y
            bump = 0.0
            for lt, vv, ss in self.events:
                if ss == s and 0 <= t - lt < 0.35:
                    bump = max(bump, math.sin(math.pi * (t - lt) / 0.35))
            col = self.slot_col(v)
            yy = y + 8 * bump
            rrect(c, x, yy, P.DX - 4, P.SLOT_H, 8)
            c.set_source_rgba(*col, 0.16 + 0.5 * bump)
            c.fill_preserve()
            c.set_line_width(2.5)
            c.set_source_rgba(*col, 0.95)
            c.stroke()
            if bump and v:
                gg = cairo.RadialGradient(x + P.DX / 2, y, 2, x + P.DX / 2, y, 110)
                gg.add_color_stop_rgba(0, *col, 0.55 * bump)
                gg.add_color_stop_rgba(1, *col, 0)
                c.set_source(gg)
                c.arc(x + P.DX / 2, y, 110, 0, 2 * math.pi)
                c.fill()
            self.text(f"{v}", x + (P.DX - 4) / 2, yy + P.SLOT_H / 2, P.DX * (0.40 if v >= 100 else 0.47), (*mix(col, (1, 1, 1), 0.4), 1))
        # floating "+N" labels
        for lt, v, s in self.events:
            q2 = t - lt
            if v and 0 <= q2 < 1.1:
                x = min(W - 110, max(110, P.SLOT_X0 + s * P.DX + P.DX / 2))   # keep big labels on screen
                col = self.slot_col(v)
                self.text(f"+{v}", x, P.SLOT_Y - 30 - 140 * ease_out(q2), 34 + v * 0.7, (*col, 1 - ease(q2)), glow=col)
        # balls
        for b in self.balls:
            qb = t - b["t0"]
            if 0 <= qb < b["tl"]:
                p = b["path"]
                k = min(len(p) - 1, int(qb * FPS * 8))
                spr = self.ball_spr[b["col"]]
                for j in (12, 8, 4):                      # neon trail
                    _, tx, ty = p[max(0, k - j * 2)]
                    c.save()
                    c.set_source_surface(spr, tx - spr.get_width() / 2, ty - spr.get_height() / 2)
                    c.paint_with_alpha(0.12 + 0.05 * (12 - j) / 4)
                    c.restore()
                _, bx, by = p[k]
                c.set_source_surface(spr, bx - spr.get_width() / 2, by - spr.get_height() / 2)
                c.paint()
        self.surface.flush()
        return bytes(self.surface.get_data())

    # -------------------------------------------------------------- sound
    def soundtrack(self):
        m = Mixer(DURATION + T_OFFSET + 1)
        rng = m.rng
        buckets = {}
        for b in self.balls:
            for th, idx, sp in b["hits"]:
                tt = b["t0"] + th
                key = int(tt * 80)
                if buckets.get(key, 0) >= 2:             # dense rain stays crisp
                    continue
                buckets[key] = buckets.get(key, 0) + 1
                m.put(glass_tick(penta_hz(P.PINS[idx][2] // 2, 72)), tt, min(0.3, 0.06 + sp / 3000))
        for lt, v, s in self.events:
            if v == 0:
                m.put(thunk(85, 0.25, rng), lt, 0.35)
            elif v <= 3:
                m.put(bell(penta_hz(v + 4, 67), 1.0), lt, 0.3)
            elif v <= 15:
                for j, semi in enumerate([0, 4, 7]):
                    m.put(bell(440 * 2 ** ((67 + semi - 69) / 12), 1.4), lt + j * 0.05, 0.3)
            else:
                for j, semi in enumerate([0, 4, 7, 12, 16, 19, 24, 28]):
                    m.put(bell(440 * 2 ** ((60 + semi - 69) / 12), 2.2), lt + j * 0.07, 0.4)
                m.put(whoosh(1.4, 200, 3000, rng), lt, 0.35)
                for j in range(min(v, 40)):               # coin cascade
                    m.put(glass_tick(1800 + 2200 * rng.random()), lt + 0.25 + j * 0.035, 0.12)
        return m


def render(out_path, lib=None):
    import os, subprocess, tempfile
    from pathlib import Path
    from . import common
    v = Chain(lib or library())
    n = int(DURATION * FPS)
    out_path = Path(out_path)
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        wav = os.path.join(tmp, "a.wav")
        mx = v.soundtrack()
        mx.buf = mx.buf[int(T_OFFSET * SR):]          # video starts T_OFFSET s into the run
        mx.write(wav, length=DURATION, wrap=False)
        tmpv = os.path.join(tmp, "v.mp4")
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", "-t", f"{DURATION:.3f}", tmpv]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(n):
            p.stdin.write(v.render_frame(i))
        p.stdin.close()
        err = p.stderr.read().decode()
        if p.wait() != 0:
            raise RuntimeError(err)
        os.replace(tmpv, out_path)
    return out_path, v
