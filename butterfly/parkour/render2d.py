"""Renderer for the 2D parkour probe "DOMINO DROP TOWER" (15 s, 1080x1920, 60 fps).

Physics comes from level2d (pymunk); here: time map (slow motion over the jump), camera
(smoothed vertical follow + slight zoom), cairo drawing in a blueprint look, sound built
from the real collision events, and a whip-pan back to the first frame (seamless loop).
TikTok safe zones: world x 0..1080 is mapped to screen x 150..960, focus at screen y ~850.
"""
from __future__ import annotations

import math

import cairo
import numpy as np

from butterfly.parkour import level2d as L
from butterfly.satisfy.common import (FPS, H, N_FRAMES, SR, W, Mixer, bell, dithered_bg, ease,
                                      ease_out, glass_tick, major_hz, mallet, thunk, tick, whoosh)

PARAMS = {"a_pos": (150, 280), "a_vel": (320, 0), "hammer_pivot": (380, 66), "hammer_phase": -1.43}
CUP_TOP = 2420.0
SLOW_FROM, SLOW_TO, SLOW = 9.0, 10.13, 0.42     # sim seconds of the jump, playback speed there
WHIP = 36                                       # frames of the whip pan back to frame 0
ANCHOR_X, ANCHOR_Y, BASE_S = 540.0, 880.0, 1.1
TITLE = "WILL IT LAND IN THE CUP?"

PAL = {
    "bg_in": (0.07, 0.16, 0.31), "bg_out": (0.015, 0.04, 0.10),
    "grid": (0.55, 0.80, 1.0), "steel": (0.70, 0.75, 0.82), "steel_dk": (0.30, 0.34, 0.42),
    "glow": (1.0, 0.62, 0.22), "wood": (0.55, 0.34, 0.18), "ivory": (0.97, 0.95, 0.88),
    "ballA": (0.95, 0.18, 0.22), "ballB": (1.0, 0.78, 0.18), "gold": (1.0, 0.80, 0.30),
    "spike": (0.85, 0.22, 0.25),
}


# ----------------------------------------------------------------------------- simulation + timing
def run_sim():
    p = dict(PARAMS)
    cup, _ = L.design_cup(p, cup_top=CUP_TOP)
    p["cup"] = cup
    res = L.simulate(p, seconds=15.0)
    res["cup"] = cup
    return res


def sim_speed(s):
    if s < SLOW_FROM - 0.12:
        return 1.0
    if s < SLOW_FROM:
        return 1.0 - (1.0 - SLOW) * ease((s - (SLOW_FROM - 0.12)) / 0.12)
    if s < SLOW_TO:
        return SLOW
    if s < SLOW_TO + 0.15:
        return SLOW + (1.0 - SLOW) * ease((s - SLOW_TO) / 0.15)
    return 1.0


def time_map():
    """sim time for every video frame (before the whip pan)."""
    out, s = [], 0.0
    for _ in range(N_FRAMES):
        out.append(s)
        s += sim_speed(s) / FPS
    return np.array(out)


def state_at(frames, s):
    """Linear interpolation of the recorded 60 Hz states at sim time s."""
    f = max(0.0, min(len(frames) - 1.001, s * FPS))
    i, u = int(f), f - int(f)
    a, b = frames[i], frames[i + 1]

    def lerp(p, q):
        return tuple(x + (y - x) * u for x, y in zip(p, q))
    return {"A": lerp(a["A"], b["A"]), "B": lerp(a["B"], b["B"]),
            "doms": [lerp(p, q) for p, q in zip(a["doms"], b["doms"])],
            "hammer": a["hammer"] + (b["hammer"] - a["hammer"]) * u}


def landing_time(res):
    for e in res["events"]:
        if 5 in e[1] and e[2] > 1000:
            return e[0]
    return 10.15


# ----------------------------------------------------------------------------- camera
def camera_track(res, smap, t_land):
    """Smoothed focus (x, y) + zoom amount per video frame."""
    n_act = N_FRAMES - WHIP
    xs, ys, zs = [], [], []
    for k in range(N_FRAMES):
        s = smap[min(k, n_act - 1)]
        st = state_at(res["frames"], s)
        if s < 5.3:
            fx, fy = st["A"][0], st["A"][1]
        elif s < 7.3:
            u = ease((s - 5.3) / 1.6)
            fx, fy = 380 + 560 * u, 1640
        elif s < t_land:
            fx, fy = st["B"][0], st["B"][1]
        else:
            fx, fy = res["cup"][0], CUP_TOP + 20
        xs.append(min(730.0, max(430.0, fx)))
        ys.append(min(2380.0, max(560.0, fy)))
        z = ease((s - (SLOW_FROM - 0.5)) / 0.5) if s < t_land + 0.3 else 1.0 - 0.6 * ease((s - t_land - 0.3) / 1.0)
        zs.append(z)
    sig = 20
    ker = np.exp(-0.5 * (np.arange(-3 * sig, 3 * sig + 1) / sig) ** 2)
    ker /= ker.sum()

    def smooth(a):
        a = np.array(a)
        pad = np.concatenate([np.full(3 * sig, a[0]), a, np.full(3 * sig, a[-1])])
        return np.convolve(pad, ker, "valid")
    return smooth(xs), smooth(ys), smooth(zs)


def cam_params(cx, cy, z):
    return cx, cy, BASE_S + 0.2 * z


def to_screen(cam, x, y):
    cx, cy, s = cam
    return ANCHOR_X + (x - cx) * s, ANCHOR_Y + (y - cy) * s


# ----------------------------------------------------------------------------- drawing helpers
def _seg_path(c, a, b):
    c.move_to(*a)
    c.line_to(*b)


def draw_rail(c, a, b, r, truss=False):
    ax, ay = a
    bx, by = b
    L_ = math.hypot(bx - ax, by - ay) or 1
    nx, ny = -(by - ay) / L_, (bx - ax) / L_
    if ny < 0:
        nx, ny = -nx, -ny                 # normal pointing down (under the rail)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    if truss and L_ > 150:
        off = 34
        p0 = (ax + nx * off, ay + ny * off)
        p1 = (bx + nx * off, by + ny * off)
        c.set_source_rgba(*PAL["steel_dk"], 0.9)
        c.set_line_width(5)
        _seg_path(c, p0, p1)
        c.stroke()
        n = max(2, int(L_ / 60))
        c.set_line_width(3.5)
        for k in range(n):
            u0, u1 = k / n, (k + 0.5) / n
            u2 = (k + 1) / n
            q0 = (ax + (bx - ax) * u0, ay + (by - ay) * u0)
            q1 = (p0[0] + (p1[0] - p0[0]) * u1, p0[1] + (p1[1] - p0[1]) * u1)
            q2 = (ax + (bx - ax) * u2, ay + (by - ay) * u2)
            c.move_to(*q0)
            c.line_to(*q1)
            c.line_to(*q2)
        c.stroke()
    # shadow
    c.set_source_rgba(0, 0, 0, 0.35)
    c.set_line_width(2 * r + 6)
    _seg_path(c, (ax + 5, ay + 8), (bx + 5, by + 8))
    c.stroke()
    # warm under-glow
    c.set_source_rgba(*PAL["glow"], 0.16)
    c.set_line_width(2 * r + 14)
    _seg_path(c, a, b)
    c.stroke()
    # body
    c.set_source_rgb(*PAL["steel_dk"])
    c.set_line_width(2 * r + 2)
    _seg_path(c, a, b)
    c.stroke()
    c.set_source_rgb(*PAL["steel"])
    c.set_line_width(2 * r - 3)
    _seg_path(c, a, b)
    c.stroke()
    c.set_source_rgba(1, 1, 1, 0.55)
    c.set_line_width(2.2)
    _seg_path(c, (ax - nx * (r - 3), ay - ny * (r - 3)), (bx - nx * (r - 3), by - ny * (r - 3)))
    c.stroke()


def draw_bolt(c, x, y, r=6):
    c.arc(x, y, r, 0, 2 * math.pi)
    c.set_source_rgb(*PAL["steel_dk"])
    c.fill()
    c.arc(x - 1.2, y - 1.2, r * 0.55, 0, 2 * math.pi)
    c.set_source_rgba(1, 1, 1, 0.6)
    c.fill()


def draw_ball(c, x, y, ang, col, trail=None):
    R = L.BALL_R
    if trail:
        for k, (tx, ty) in enumerate(trail):
            a = 0.18 * (k + 1) / len(trail)
            c.arc(tx, ty, R * (0.55 + 0.45 * (k + 1) / len(trail)), 0, 2 * math.pi)
            c.set_source_rgba(*col, a)
            c.fill()
    c.arc(x + 6, y + 9, R, 0, 2 * math.pi)
    c.set_source_rgba(0, 0, 0, 0.35)
    c.fill()
    g = cairo.RadialGradient(x - R * 0.35, y - R * 0.4, R * 0.1, x, y, R * 1.05)
    hi = tuple(min(1, v * 0.5 + 0.55) for v in col)
    g.add_color_stop_rgb(0, *hi)
    g.add_color_stop_rgb(0.45, *col)
    g.add_color_stop_rgb(1, *(v * 0.35 for v in col))
    c.arc(x, y, R, 0, 2 * math.pi)
    c.set_source(g)
    c.fill()
    # spin stripe (shows the real rotation)
    c.save()
    c.arc(x, y, R - 1, 0, 2 * math.pi)
    c.clip()
    c.translate(x, y)
    c.rotate(ang)
    c.set_source_rgba(1, 1, 1, 0.55)
    c.set_line_width(5)
    c.move_to(-R, -R * 0.15)
    c.curve_to(-R * 0.3, R * 0.2, R * 0.3, R * 0.2, R, -R * 0.15)
    c.stroke()
    c.restore()
    c.arc(x - R * 0.38, y - R * 0.42, R * 0.22, 0, 2 * math.pi)
    c.set_source_rgba(1, 1, 1, 0.85)
    c.fill()


PIPS = [(3, 5), (1, 4), (6, 2), (2, 2), (5, 3), (4, 6), (1, 1), (6, 4), (3, 3), (2, 5), (5, 6), (6, 6)]
_PIP_POS = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)],
            4: [(-1, -1), (1, -1), (-1, 1), (1, 1)], 5: [(-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)],
            6: [(-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 0), (1, 1)]}


def draw_domino(c, x, y, ang, pips):
    w, h = L.DOMINO_W, L.DOMINO_H
    c.save()
    c.translate(x + 4, y + 6)
    c.rotate(ang)
    c.rectangle(-w / 2, -h / 2, w, h)
    c.set_source_rgba(0, 0, 0, 0.3)
    c.fill()
    c.restore()
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    g = cairo.LinearGradient(-w / 2, 0, w / 2, 0)
    g.add_color_stop_rgb(0, *PAL["ivory"])
    g.add_color_stop_rgb(1, *(v * 0.8 for v in PAL["ivory"]))
    c.rectangle(-w / 2, -h / 2, w, h)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgb(0.25, 0.22, 0.2)
    c.set_line_width(1.6)
    c.stroke()
    c.move_to(-w / 2 + 2, 0)
    c.line_to(w / 2 - 2, 0)
    c.stroke()
    for half, n in zip((-1, 1), pips):
        for px, py in _PIP_POS[n]:
            c.arc(px * 4.2, half * h / 4 + py * 13, 2.2, 0, 2 * math.pi)
            c.set_source_rgb(0.1, 0.1, 0.12)
            c.fill()
    c.restore()


def draw_hammer(c, pivot, ang):
    px, py = pivot
    # ceiling bracket
    c.rectangle(px - 46, py - 26, 92, 14)
    c.set_source_rgb(*PAL["steel_dk"])
    c.fill()
    c.save()
    c.translate(px, py)
    c.rotate(ang)
    c.set_source_rgba(0, 0, 0, 0.3)
    c.rectangle(-26 + 5, 250 + 8, 52, 50)
    c.fill()
    c.set_source_rgb(*PAL["steel_dk"])
    c.set_line_width(10)
    c.move_to(0, 0)
    c.line_to(0, 252)
    c.stroke()
    c.set_source_rgba(1, 1, 1, 0.3)
    c.set_line_width(2.5)
    c.move_to(-2.5, 6)
    c.line_to(-2.5, 248)
    c.stroke()
    g = cairo.LinearGradient(-26, 0, 26, 0)
    g.add_color_stop_rgb(0, 0.42, 0.45, 0.52)
    g.add_color_stop_rgb(0.4, 0.62, 0.66, 0.72)
    g.add_color_stop_rgb(1, 0.22, 0.24, 0.3)
    c.rectangle(-26, 250, 52, 50)
    c.set_source(g)
    c.fill()
    # hazard stripes
    c.save()
    c.rectangle(-26, 266, 52, 18)
    c.clip()
    c.set_source_rgb(1.0, 0.78, 0.1)
    c.paint()
    c.set_source_rgb(0.08, 0.08, 0.1)
    for k in range(-4, 6):
        c.move_to(-26 + k * 14, 284)
        c.line_to(-26 + k * 14 + 7, 284)
        c.line_to(-26 + k * 14 + 25, 266)
        c.line_to(-26 + k * 14 + 18, 266)
        c.close_path()
    c.fill()
    c.restore()
    c.restore()
    draw_bolt(c, px, py, 9)


def draw_spikes(c, x0, x1, y):
    n = int((x1 - x0) / 34)
    dx = (x1 - x0) / n
    c.rectangle(x0 - 6, y, x1 - x0 + 12, 22)
    c.set_source_rgb(*PAL["steel_dk"])
    c.fill()
    for k in range(n):
        xa = x0 + k * dx
        c.move_to(xa, y)
        c.line_to(xa + dx / 2, y - 46)
        c.line_to(xa + dx, y)
        c.close_path()
        g = cairo.LinearGradient(xa, 0, xa + dx, 0)
        g.add_color_stop_rgb(0, *(v * 1.1 for v in PAL["spike"]))
        g.add_color_stop_rgb(0.5, *PAL["spike"])
        g.add_color_stop_rgb(1, *(v * 0.45 for v in PAL["spike"]))
        c.set_source(g)
        c.fill()
        c.move_to(xa + dx / 2, y - 46)
        c.line_to(xa + dx / 2 - 3, y - 30)
        c.set_source_rgba(1, 1, 1, 0.6)
        c.set_line_width(1.5)
        c.stroke()


def draw_cup(c, cup, glow):
    cx, cy = cup
    half, depth = 82, 150
    if glow > 0:
        g = cairo.RadialGradient(cx, cy + depth / 2, 10, cx, cy + depth / 2, 260)
        g.add_color_stop_rgba(0, *PAL["gold"], 0.55 * glow)
        g.add_color_stop_rgba(1, *PAL["gold"], 0)
        c.arc(cx, cy + depth / 2, 260, 0, 2 * math.pi)
        c.set_source(g)
        c.fill()
    # back wall (darker inside)
    c.rectangle(cx - half, cy, 2 * half, depth)
    c.set_source_rgba(0.25, 0.17, 0.05, 0.85)
    c.fill()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for lw, col in ((22, (0.45, 0.30, 0.05)), (16, PAL["gold"])):
        c.move_to(cx - half, cy)
        c.line_to(cx - half, cy + depth)
        c.line_to(cx + half, cy + depth)
        c.line_to(cx + half, cy)
        c.set_source_rgb(*col)
        c.set_line_width(lw)
        c.stroke()
    c.move_to(cx - half - 4, cy + 4)
    c.line_to(cx - half - 4, cy + depth - 6)
    c.set_source_rgba(1, 1, 1, 0.6)
    c.set_line_width(3)
    c.stroke()
    # pedestal
    c.rectangle(cx - 30, cy + depth + 8, 60, 2700 - (cy + depth + 8))
    c.set_source_rgb(*PAL["steel_dk"])
    c.fill()


def draw_text(c, txt, x, y, size, alpha=1.0, scale=1.0, col=(1, 1, 1)):
    if alpha <= 0.01:
        return
    c.save()
    c.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(size)
    ext = c.text_extents(txt)
    c.translate(x, y)
    c.scale(scale, scale)
    c.move_to(-ext.width / 2 - ext.x_bearing, ext.height / 2)
    c.text_path(txt)
    c.set_source_rgba(0, 0, 0, 0.75 * alpha)
    c.set_line_width(size * 0.16)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke_preserve()
    c.set_source_rgba(*col, alpha)
    c.fill()
    c.restore()


# ----------------------------------------------------------------------------- confetti
def make_confetti(cup, n=140, seed=11):
    rng = np.random.default_rng(seed)
    cx, cy = cup
    parts = []
    for _ in range(n):
        ang = -math.pi / 2 + rng.uniform(-0.9, 0.9)
        sp = rng.uniform(500, 1500)
        parts.append({"x": cx + rng.uniform(-60, 60), "y": cy, "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp,
                      "rot": rng.uniform(0, 6.3), "vr": rng.uniform(-14, 14),
                      "col": [(1.0, 0.8, 0.2), (0.3, 0.85, 1.0), (1.0, 0.35, 0.45), (0.6, 1.0, 0.5),
                              (1, 1, 1)][rng.integers(0, 5)],
                      "w": rng.uniform(8, 16), "h": rng.uniform(4, 8)})
    return parts


def confetti_at(parts, dt):
    out = []
    for p in parts:
        drag = 2.2
        e = math.exp(-drag * dt)
        vx = p["vx"] * e
        x = p["x"] + p["vx"] * (1 - e) / drag
        vt = 900.0 / drag                                   # terminal fall speed (g / drag)
        y = p["y"] + vt * dt + (p["vy"] - vt) * (1 - e) / drag
        out.append((x, y, p["rot"] + p["vr"] * dt, p, vx))
    return out


# ----------------------------------------------------------------------------- frame renderer
class Renderer:
    def __init__(self):
        self.res = run_sim()
        self.cup = self.res["cup"]
        self.smap = time_map()
        self.t_land = landing_time(self.res)
        self.cam_x, self.cam_y, self.cam_z = camera_track(self.res, self.smap, self.t_land)
        self.bg = dithered_bg(PAL["bg_in"], PAL["bg_out"], cy=H * 0.45, radius=H * 0.75)
        self.conf = make_confetti(self.cup)
        # video time of the landing
        self.v_land = float(np.interp(self.t_land, self.smap, np.arange(N_FRAMES) / FPS))
        self.surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.acc = None

    # one image at (video frame k-ish): sim time s, camera cam, extra flags
    def draw(self, c, s, cam, t_video, show_fx=True):
        st = state_at(self.res["frames"], s)
        c.set_source_surface(self.bg, 0, 0)
        c.paint()
        cx, cy, sc = cam
        c.save()
        c.translate(ANCHOR_X, ANCHOR_Y)
        c.scale(sc, sc)
        c.translate(-cx, -cy)
        # blueprint grid (world space)
        wx0, wy0 = cx - ANCHOR_X / sc, cy - ANCHOR_Y / sc
        wx1, wy1 = cx + (W - ANCHOR_X) / sc, cy + (H - ANCHOR_Y) / sc
        for step, a, lw in ((60, 0.05, 1.2), (300, 0.10, 2.0)):
            c.set_source_rgba(*PAL["grid"], a)
            c.set_line_width(lw)
            gx = math.floor(wx0 / step) * step
            while gx <= wx1:
                c.move_to(gx, wy0)
                c.line_to(gx, wy1)
                gx += step
            gy = math.floor(wy0 / step) * step
            while gy <= wy1:
                c.move_to(wx0, gy)
                c.line_to(wx1, gy)
                gy += step
            c.stroke()
        # pit spikes + cup
        draw_spikes(c, 120, self.cup[0] - 110, 2640)
        draw_spikes(c, self.cup[0] + 110, 1070, 2640)
        land_k = max(0.0, t_video - self.v_land) if show_fx else 0.0
        glow = 0.0
        if show_fx and t_video >= self.v_land:
            glow = 0.6 + 0.4 * math.exp(-land_k * 2.0) + 0.15 * math.sin(land_k * 6)
        elif show_fx and s > SLOW_FROM - 0.3:
            glow = 0.25 + 0.15 * math.sin(t_video * 9)
        draw_cup(c, self.cup, glow)
        # rails
        for name, (a, b, r) in L.STATIC_SEGS.items():
            draw_rail(c, a, b, r, truss=name in ("r1", "r2", "r4"))
        for name in ("r1", "r2", "r4", "shelf"):
            a, b, _ = L.STATIC_SEGS[name]
            draw_bolt(c, *a)
            draw_bolt(c, *b)
        # shelf planks (wood over the rail)
        a, b, r = L.STATIC_SEGS["shelf"]
        g = cairo.LinearGradient(0, a[1] - r, 0, a[1] + r)
        g.add_color_stop_rgb(0, 0.78, 0.52, 0.30)
        g.add_color_stop_rgb(1, 0.42, 0.24, 0.12)
        c.rectangle(a[0], a[1] - r, b[0] - a[0], 2 * r)
        c.set_source(g)
        c.fill()
        # dominoes
        for (x, y, ang), pips in zip(st["doms"], PIPS):
            draw_domino(c, x, y, ang, pips)
        # hammer
        draw_hammer(c, PARAMS["hammer_pivot"], st["hammer"])
        # balls with speed trails
        for key, col in (("A", PAL["ballA"]), ("B", PAL["ballB"])):
            x, y, ang, v = st[key]
            trail = None
            if v > 420:
                trail = []
                for k in range(8, 0, -1):
                    sp = state_at(self.res["frames"], max(0.0, s - k * 0.012))[key]
                    trail.append((sp[0], sp[1]))
            draw_ball(c, x, y, ang, col, trail)
        # confetti + rings after the landing
        if show_fx and t_video >= self.v_land:
            dt = t_video - self.v_land
            for k in range(3):
                rr = (dt - k * 0.12) * 900
                if 0 < rr < 900:
                    c.arc(self.cup[0], self.cup[1] + 60, rr, 0, 2 * math.pi)
                    c.set_source_rgba(*PAL["gold"], max(0, 0.6 * (1 - rr / 900)))
                    c.set_line_width(8)
                    c.stroke()
            for x, y, rot, p, vx in confetti_at(self.conf, dt):
                c.save()
                c.translate(x, y)
                c.rotate(rot)
                c.scale(1, abs(math.cos(rot * 1.7)) + 0.15)
                c.rectangle(-p["w"] / 2, -p["h"] / 2, p["w"], p["h"])
                c.set_source_rgb(*p["col"])
                c.fill()
                c.restore()
        c.restore()
        # overlay texts (screen space, inside the TikTok safe zone)
        if show_fx:
            a_title = 1.0 - ease((t_video - 2.2) / 0.5)
            draw_text(c, TITLE, 545, 300, 54, a_title)
            if t_video >= self.v_land:
                dt = t_video - self.v_land
                sc_ = 0.6 + 0.4 * ease_out(dt / 0.35) + 0.04 * math.sin(dt * 5)
                draw_text(c, "PERFECT LANDING!", 545, 330, 74, min(1, dt / 0.15), sc_, (1.0, 0.86, 0.35))

    def frame(self, k):
        n_act = N_FRAMES - WHIP
        t_video = k / FPS
        c = cairo.Context(self.surf)
        if k < n_act:
            cam = cam_params(self.cam_x[k], self.cam_y[k], self.cam_z[k])
            self.draw(c, self.smap[k], cam, t_video)
            return bytes(self.surf.get_data())
        # whip pan: camera races back up to the start view; the world resets under the motion blur
        end_cam = cam_params(self.cam_x[n_act - 1], self.cam_y[n_act - 1], self.cam_z[n_act - 1])
        start_cam = cam_params(self.cam_x[0], self.cam_y[0], self.cam_z[0])
        sub = 6
        acc = np.zeros((H, W, 4), np.float32)
        for j in range(sub):
            u = (k - n_act + (j + 0.5) / sub) / WHIP
            e = ease(u)
            cam = tuple(a + (b - a) * e for a, b in zip(end_cam, start_cam))
            if u < 0.5:
                self.draw(c, self.smap[n_act - 1] + (k - n_act) / FPS, cam, t_video)
            else:
                self.draw(c, 0.0, cam, 0.0, show_fx=False)
                draw_text(c, TITLE, 545, 300, 54, ease((u - 0.5) / 0.5))
            self.surf.flush()
            acc += np.frombuffer(self.surf.get_data(), np.uint8).reshape(H, W, 4)
        acc /= sub
        return np.clip(acc + 0.5, 0, 255).astype(np.uint8).tobytes()


# ----------------------------------------------------------------------------- sound
def _ramp_seg(x, y):
    """distance from (x, y) to the nearest static rail minus radii (contact test for rolling noise)."""
    best = 1e9
    for a, b, r in L.STATIC_SEGS.values():
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        u = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        d = math.hypot(x - ax - u * dx, y - ay - u * dy) - r - L.BALL_R
        best = min(best, d)
    return best


def build_audio(rd: Renderer):
    mx = Mixer()
    rng = np.random.default_rng(5)
    n_act = N_FRAMES - WHIP
    vt = np.arange(N_FRAMES) / FPS
    s_end = rd.smap[n_act - 1]

    def v_of(s):
        return float(np.interp(s, rd.smap, vt))
    cup_hit = False
    for (s, kinds, imp, pt) in rd.res["events"]:
        if s > s_end:
            continue
        t = v_of(s)
        g = min(1.0, imp / 900.0)
        if kinds == (1, 2):
            mx.put(glass_tick(rng.uniform(1700, 2500), rng), t, 0.10 + 0.35 * g)
            if imp > 500:
                mx.put(thunk(rng.uniform(90, 130), 0.3, rng), t, 0.25 * g)
        elif kinds == (3, 3):
            k = int(round((pt[0] - 340) / 52))
            mx.put(tick(rng.uniform(1300, 1700), rng, bright=0.5), t, 0.35)
            mx.put(mallet(major_hz(max(0, k), 67)), t, 0.20)
        elif kinds in ((2, 3), (1, 3)):
            mx.put(thunk(rng.uniform(140, 200), 0.25, rng), t, 0.18 + 0.2 * g)
        elif kinds == (2, 5):
            mx.put(thunk(110, 0.45, rng), t, 0.5 * g + 0.1)
            if not cup_hit and imp > 1000:
                cup_hit = True
                for j, step in enumerate((0, 2, 4, 7, 9, 11)):
                    mx.put(bell(major_hz(step, 72), 2.4), t + 0.07 * j, 0.22)
                for j in range(24):
                    mx.put(tick(rng.uniform(2500, 4500), rng, bright=0.4), t + 0.05 + rng.uniform(0, 0.9), 0.08)
    # rolling rumble (continuous, from real speed + contact)
    amp = np.zeros(N_FRAMES)
    for k in range(n_act):
        st = state_at(rd.res["frames"], rd.smap[k])
        for key in ("A", "B"):
            x, y, _, v = st[key]
            if v > 25 and _ramp_seg(x, y) < 3.0:
                amp[k] += 0.09 * min(1.4, (v / 900.0) ** 0.8)
    env = np.interp(np.arange(len(mx.buf)) / SR, vt, amp, right=0.0)
    n = rng.standard_normal(len(mx.buf))
    rumble = np.convolve(n, np.ones(40) / 40, "same") - np.convolve(n, np.ones(220) / 220, "same")
    mx.buf += rumble * env * 6.0
    # hammer swooshes (each pass through the bottom), loudest at the near miss
    ph = PARAMS["hammer_phase"]
    for j in range(-1, 12):
        s = (j * math.pi - ph) / 2.2
        if 0 <= s <= s_end:
            near = abs(s - 0.65) < 0.2
            pivot_y = PARAMS["hammer_pivot"][1]
            kk = min(N_FRAMES - 1, int(v_of(s) * FPS))
            vis = -100 < to_screen((rd.cam_x[kk], rd.cam_y[kk], BASE_S), 0, pivot_y + 280)[1] < H
            mx.put(whoosh(0.42, 250, 2200, rng), v_of(s) - 0.21, 0.55 if near else (0.18 if vis else 0.04))
    # slow-mo drop + jump whoosh
    t0 = v_of(SLOW_FROM)
    tt = np.arange(int(1.6 * SR)) / SR
    drop = np.sin(2 * np.pi * (70 * tt - 18 * tt ** 2)) * np.exp(-tt * 1.6) * np.minimum(1, tt / 0.05)
    mx.put(drop, t0 - 0.1, 0.35)
    mx.put(whoosh(1.2, 150, 1500, rng), t0, 0.35)
    # tension riser over the slow-motion flight, cut hard at the landing
    dur = max(0.3, rd.v_land - t0)
    tt = np.arange(int(dur * SR)) / SR
    f = 180 + 520 * (tt / dur) ** 2
    rise = (np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.5 + np.sin(2 * np.pi * np.cumsum(f * 1.5) / SR) * 0.25)
    nz = rng.standard_normal(len(tt))
    nz = np.convolve(nz, np.ones(6) / 6, "same") - np.convolve(nz, np.ones(60) / 60, "same")
    env = (tt / dur) ** 1.6 * np.minimum(1, (dur - tt) / 0.01)
    mx.put((rise + nz * 0.8) * env, t0, 0.32)
    # whip pan back to the start
    mx.put(whoosh(WHIP / FPS + 0.15, 400, 5000, rng), (n_act - 4) / FPS, 0.5)
    # gentle limiter
    pk = np.percentile(np.abs(mx.buf), 99.95) or 1.0
    mx.buf = np.tanh(mx.buf / pk * 1.1)
    return mx
