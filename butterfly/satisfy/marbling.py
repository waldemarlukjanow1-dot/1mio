"""Testvideo 03 - UNEXPECTED SATISFYING: "Ink Marbling" (Ebru).

Paint drops land on dark water and push each other into perfect rings, a comb of
tines drags feathers through them, a vortex twists the whole picture into a
galaxy - then a sheet of paper is laid on top and lifted away with the print,
leaving clean water for the next drops (= the first frame -> seamless loop).

The pattern is exact "mathematical marbling" (Jaffer & Lu): every operation is an
invertible map of the plane, so each pixel finds its paint by running the
operations backwards. Crisp, never smeared, impossible to fake by hand.
"""
from __future__ import annotations

import math

import cairo
import numpy as np

from .common import (FPS, H, N_FRAMES, SR, W, Mixer, _t, bell, ease, ease_out, encode, hsv, mix, penta_hz,
                     thunk, whoosh)

SC = 2                                  # compute at 540x960, upscale x2 (soft ink edges, 4x faster)
GW, GH = W // SC, H // SC
WATER = np.array([0.055, 0.075, 0.12])
INKS = [hsv(8, 0.72, 0.95), hsv(42, 0.20, 0.98), hsv(178, 0.70, 0.78), hsv(44, 0.78, 0.98), hsv(330, 0.62, 0.88)]

PAPER_IN, PAPER_LIFT, CLEAN_T = 12.45, 13.05, 13.90
COMB1, COMB2, SWIRL = (5.75, 7.15), (7.25, 8.65), (8.9, 12.2)


def drop_schedule():
    """(time, x, y, radius, ink) - a centre bullseye, two satellites, four corners, rhythm speeding up."""
    groups = [((540, 900), 190, 10), ((540, 330), 140, 6), ((540, 1500), 140, 6),
              ((200, 620), 118, 4), ((880, 620), 118, 4), ((200, 1200), 118, 4), ((880, 1200), 118, 4)]
    seq = []
    for k in range(10):                                   # interleave: every group grows in turn
        for gi, ((x, y), r, n) in enumerate(groups):
            if k < n:
                seq.append((x, y, r, (k + gi) % len(INKS)))
    drops = []
    t = -0.62                                             # the first two drops land at the end of the loop
    for j, d in enumerate(seq):
        drops.append((t, *d))
        t += max(0.105, 0.31 - 0.0062 * j)                # accelerating rhythm
    return drops


DROPS = drop_schedule()
TINES = list(range(-30, W + 60, 90))


def falling(t, t0, dur):
    return 0.0 if t < t0 else 1.0 if t >= t0 + dur else ease((t - t0) / dur)


class Marbling:
    def __init__(self):
        yy, xx = np.mgrid[0:GH, 0:GW].astype(np.float32)
        self.X = (xx + 0.5) * SC
        self.Y = (yy + 0.5) * SC
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.ctx = cairo.Context(self.surface)
        self.small = cairo.ImageSurface(cairo.FORMAT_ARGB32, GW, GH)
        self.sheen = self._sheen()
        self.final_rgb = None

    # ------------------------------------------------------------------ math
    def pattern(self, t, end_loop=False):
        """RGB float image of the water surface at time t."""
        x, y = self.X.copy(), self.Y.copy()
        rgb = np.empty((GH, GW, 3), np.float32)
        rgb[:] = WATER
        done = np.zeros((GH, GW), bool)
        if end_loop:                                       # clean water after the print: only drops at t<0
            drops = [(dt + 15.0, dx, dy, r, ink) for dt, dx, dy, r, ink in DROPS if dt < 0]
            ops = []
        else:
            drops = DROPS
            ops = [("comb", 1, COMB1), ("comb", -1, COMB2), ("swirl", 0, SWIRL)]
        active_ops = [o for o in ops if t >= o[2][0]]
        # 1) run the deformations backwards (latest first)
        for kind, sgn, (a, b) in reversed(active_ops):
            pr = (t - a) / (b - a)
            if kind == "comb":
                x, y = self._inv_comb(x, y, sgn, pr)
            else:
                x, y = self._inv_swirl(x, y, ease(min(1.0, pr)))
        # 2) drops backwards (latest first): inside -> that ink, outside -> push back
        for dt, dx, dy, r, ink in reversed([d for d in drops if d[0] <= t]):
            rr = r * ease_out(min(1.0, (t - dt) / 0.42))   # the drop spreads out for 0.42 s
            if rr <= 0.5:
                continue
            ex, ey = x - dx, y - dy
            s2 = ex * ex + ey * ey
            s = np.sqrt(s2)
            cov = np.clip((rr - s) / (1.2 * SC) + 0.5, 0, 1) * (~done)
            if cov.any():
                rgb += (np.array(INKS[ink], np.float32) - rgb) * cov[..., None]
                done |= cov >= 0.999
            f = np.sqrt(np.maximum(0.0, 1 - rr * rr / np.maximum(s2, 1e-6)))
            x = dx + ex * f
            y = dy + ey * f
        return rgb

    @staticmethod
    def _inv_comb(x, y, sgn, pr):
        """Vertical tines moving down (sgn=1) or up (-1) - material behind the front is dragged along."""
        travel = H + 400
        front = -200 + pr * travel if sgn > 0 else H + 200 - pr * travel
        lam, alpha = 24.0, 105.0                # every tine drags its own feather (contributions add up)
        off = 0 if sgn > 0 else 45
        z0 = np.zeros_like(x)
        for tx in TINES:
            z0 += lam / (np.abs(x - (tx + off)) + lam)
        z0 -= z0.mean()                          # pure shear, no net drift of the whole picture
        behind = (front - y) if sgn > 0 else (y - front)
        w = np.clip(behind / 220.0, 0, 1)
        w = w * w * (3 - 2 * w)
        z = alpha * z0 * w
        return x, y - sgn * z

    @staticmethod
    def _inv_swirl(x, y, pr):
        cx, cy = W / 2, H / 2
        ex, ey = x - cx, y - cy
        r = np.sqrt(ex * ex + ey * ey)
        ang = -pr * 3.2 * np.exp(-r / 430.0)
        c, s = np.cos(ang), np.sin(ang)
        return cx + ex * c - ey * s, cy + ex * s + ey * c

    # ------------------------------------------------------------------ drawing
    def _sheen(self):
        """Static water lighting: soft top light + vignette, as an overlay surface."""
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        c = cairo.Context(s)
        g = cairo.RadialGradient(W * 0.35, H * 0.18, 50, W * 0.5, H * 0.45, H * 0.9)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.10)
        g.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
        g.add_color_stop_rgba(1, 0, 0, 0, 0.45)
        c.set_source(g)
        c.paint()
        return s

    def blit(self, rgb, dest_ctx, x=0, y=0, scale=1.0):
        a = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
        buf = np.ndarray(shape=(GH, GW, 4), dtype=np.uint8, buffer=self.small.get_data())
        buf[..., 0], buf[..., 1], buf[..., 2], buf[..., 3] = a[..., 2], a[..., 1], a[..., 0], 255
        self.small.mark_dirty()
        dest_ctx.save()
        dest_ctx.translate(x, y)
        dest_ctx.scale(SC * scale, SC * scale)
        dest_ctx.set_source_surface(self.small, 0, 0)
        dest_ctx.get_source().set_filter(cairo.FILTER_BILINEAR)
        dest_ctx.paint()
        dest_ctx.restore()

    def draw_drop_fx(self, t, end_loop):
        """Falling droplet (0.22 s before impact) + impact ripple ring (0.6 s)."""
        c = self.ctx
        drops = [(d[0] + 15.0, *d[1:]) for d in DROPS if d[0] < 0] if end_loop else DROPS
        for dt, dx, dy, r, ink in drops:
            col = INKS[ink]
            if dt - 0.22 <= t < dt:
                k = (t - (dt - 0.22)) / 0.22               # approaching the camera: grows, shadow converges
                rad = 6 + 10 * k
                c.set_source_rgba(0, 0, 0, 0.35 * k)
                c.arc(dx + 40 * (1 - k), dy + 60 * (1 - k), rad * 1.1, 0, 2 * math.pi)
                c.fill()
                g = cairo.RadialGradient(dx - rad * 0.3, dy - rad * 0.3, 1, dx, dy, rad)
                g.add_color_stop_rgb(0, *mix(col, (1, 1, 1), 0.6))
                g.add_color_stop_rgb(1, *col)
                c.set_source(g)
                c.arc(dx, dy, rad, 0, 2 * math.pi)
                c.fill()
            if dt <= t < dt + 0.6:
                k = (t - dt) / 0.6
                c.set_line_width(3 * (1 - k) + 0.5)
                c.set_source_rgba(1, 1, 1, 0.35 * (1 - k))
                c.arc(dx, dy, r * (0.9 + 1.4 * ease_out(k)), 0, 2 * math.pi)
                c.stroke()

    def draw_comb(self, t):
        c = self.ctx
        for sgn, (a, b) in ((1, COMB1), (-1, COMB2)):
            if not (a - 0.3 <= t <= b + 0.3):
                continue
            pr = (t - a) / (b - a)
            travel = H + 400
            front = -200 + pr * travel if sgn > 0 else H + 200 - pr * travel
            off = 0 if sgn > 0 else 45
            for tx in TINES:                                # steel tines: shadow + metal body + highlight
                x = tx + off
                y0, y1 = (front - 520, front) if sgn > 0 else (front, front + 520)
                for wdt, rgba, dx in ((9, (0, 0, 0, 0.35), 4), (6, (0.62, 0.66, 0.72, 1), 0), (2, (1, 1, 1, 0.8), -1)):
                    c.new_path()
                    c.move_to(x + dx, y0)
                    c.line_to(x + dx, y1)
                    c.set_line_width(wdt)
                    c.set_source_rgba(*rgba)
                    c.stroke()
            # comb bar
            by = front - 520 if sgn > 0 else front + 520
            c.rectangle(-10, by - 14, W + 20, 28)
            g = cairo.LinearGradient(0, by - 14, 0, by + 14)
            g.add_color_stop_rgb(0, 0.85, 0.87, 0.9)
            g.add_color_stop_rgb(1, 0.45, 0.48, 0.53)
            c.set_source(g)
            c.fill()

    def draw_paper(self, t):
        """Paper is laid on (12.45-12.95), presses (to 13.05), then lifts away with the print (to 13.9)."""
        c = self.ctx
        if PAPER_IN <= t < PAPER_LIFT:
            k = ease_out((t - PAPER_IN) / 0.5)
            yoff = -H * (1 - k)
            c.set_source_rgba(0, 0, 0, 0.45 * k)
            c.rectangle(20, yoff + 40, W, H)
            c.fill()
            c.set_source_rgb(0.96, 0.94, 0.89)
            c.rectangle(0, yoff, W, H)
            c.fill()
        elif PAPER_LIFT <= t < CLEAN_T:
            k = ease((t - PAPER_LIFT) / (CLEAN_T - PAPER_LIFT))
            sc = 1 - 0.32 * k
            cx, cy = W / 2, H / 2 - k * (H * 1.05)
            ang = -0.18 * k
            c.save()
            c.translate(cx, cy)
            c.rotate(ang)
            c.set_source_rgba(0, 0, 0, 0.4 * (1 - k * 0.5))
            c.rectangle(-W * sc / 2 + 25, -H * sc / 2 + 45, W * sc, H * sc)
            c.fill()
            c.set_source_rgb(0.96, 0.94, 0.89)
            c.rectangle(-W * sc / 2, -H * sc / 2, W * sc, H * sc)
            c.fill()
            m = 0.05
            # the print on the paper = the final pattern, mirrored (it was face down)
            pr = self.final_rgb[:, ::-1] * 0.92 + 0.96 * 0.08
            inner = sc * (1 - 2 * m)
            self.blit(pr, c, -W * inner / 2, -H * inner / 2, inner)
            c.restore()

    def render_frame(self, i):
        t = i / FPS
        c = self.ctx
        end_loop = t >= CLEAN_T
        if self.final_rgb is None:
            self.final_rgb = self.pattern(PAPER_IN)
        if t >= PAPER_LIFT:
            rgb = self.pattern(t, end_loop=True)   # clean water (+ the first drops of the next round)
        elif t >= PAPER_IN:
            rgb = self.final_rgb
        else:
            rgb = self.pattern(t, end_loop)
        self.blit(rgb, c)
        if not (PAPER_IN <= t < CLEAN_T):
            self.draw_drop_fx(t, end_loop)
        else:
            self.draw_drop_fx(t, True)
        self.draw_comb(t)
        c.set_source_surface(self.sheen, 0, 0)
        c.paint()
        self.draw_paper(t)
        self.surface.flush()
        return bytes(self.surface.get_data())

    # ------------------------------------------------------------------ sound
    def soundtrack(self):
        m = Mixer()
        rng = m.rng

        def bloop(freq):
            """Water drop: short sine whose pitch rises (bubble resonance) + tiny splash."""
            t = _t(0.18)
            f = freq * (1 + 0.9 * (1 - np.exp(-t * 30)))
            ph = 2 * np.pi * np.cumsum(f) / SR
            n = rng.standard_normal(len(t)) * np.exp(-t * 120) * 0.15
            return np.sin(ph) * np.exp(-t * 22) * np.minimum(1, t / 0.002) + n

        for j, (dt, dx, dy, r, ink) in enumerate(DROPS):
            tt = dt if dt >= 0 else dt + 15.0
            m.put(bloop(penta_hz(j % 10, 62) / 2), tt, 0.55)
        for a, b in (COMB1, COMB2):                          # comb drags through the paint
            d = b - a
            m.put(whoosh(d, 200, 1400, rng), a, 0.22)
        m.put(whoosh(SWIRL[1] - SWIRL[0], 120, 900, rng), SWIRL[0], 0.25)
        for j, semi in enumerate([0, 7, 12, 16, 19, 24]):    # galaxy forms: shimmering chord
            m.put(bell(440 * 2 ** ((57 + semi - 69) / 12), 2.6), SWIRL[0] + 0.6 + j * 0.35, 0.2)
        m.put(whoosh(0.5, 600, 4000, rng), PAPER_IN, 0.25)   # paper glides in
        m.put(thunk(140, 0.3, rng), PAPER_IN + 0.5, 0.45)     # ... and lands
        peel = rng.standard_normal(int(0.8 * SR)) * np.exp(-np.linspace(0, 3, int(0.8 * SR)))
        peel = np.convolve(peel, np.ones(6) / 6, "same") * (rng.random(len(peel)) > 0.6)
        m.put(peel, PAPER_LIFT, 0.18)                         # wet paper peeling off
        m.put(whoosh(0.8, 500, 3500, rng), PAPER_LIFT + 0.1, 0.2)
        return m


def render(out_path):
    v = Marbling()
    return encode(v.render_frame, v.soundtrack(), out_path)
