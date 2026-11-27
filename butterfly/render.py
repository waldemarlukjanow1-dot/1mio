"""Cairo frame renderer. Draw order (back -> front), as in the references:
background -> watermark -> trails -> corpses -> ring -> particles -> live ball -> text
"""
from __future__ import annotations

import colorsys
import math
import random

import cairo


def hsv(h, s, v):
    return colorsys.hsv_to_rgb((h % 360.0) / 360.0, s, v)


def mix(c, d, k):
    return tuple(a * (1 - k) + b * k for a, b in zip(c, d))


WHITE = (1.0, 1.0, 1.0)


class Renderer:
    def __init__(self, cfg: dict, arena, sim):
        self.cfg, self.arena, self.sim = cfg, arena, sim
        v = cfg["video"]
        self.W, self.H, self.fps = int(v["width"]), int(v["height"]), int(v["fps"])
        self.R = self.W * v["ring_diameter_frac"] / 2.0
        self.cx, self.cy = self.W / 2.0, self.H * v["center_y_frac"]
        self.rb = cfg["physics"]["ball_radius"]
        self.st, self.col, self.txt = cfg["style"], cfg["colors"], cfg["text"]
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
        self.ctx = cairo.Context(self.surface)
        self.trail = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
        self.tctx = cairo.Context(self.trail)
        self.tctx.set_line_cap(cairo.LINE_CAP_ROUND)
        self.tctx.set_line_join(cairo.LINE_JOIN_ROUND)
        self.rng = random.Random(cfg["director"]["seed"] * 7919 + 1)
        self.particles: list = []
        self.corpses: list = []
        self.last_pt = None
        self.last_idx = -1
        self.ring_alive = True
        # optional effects (style.fx_*), all purely visual
        self.waves: list = []          # bounce shockwaves [x, y, age, color]
        self.corpse_flash: dict = {}   # corpse index -> [age, color]
        self.ring_flash = 0.0          # 0..1 white flash of the ring on a death
        self.tail: list = []           # recent ball positions for the comet tail
        self.static_text = self._build_text_layer()
        # events bucketed per frame
        self.ev_by_frame: dict = {}
        for ev in sim.events:
            fi = max(0, math.ceil(ev[1] * self.fps - 1e-9) - 1)
            self.ev_by_frame.setdefault(fi, []).append(ev)

    # ---------- helpers -------------------------------------------------
    def P(self, x, y):
        return self.cx + x * self.R, self.cy + y * self.R

    def ball_color(self, idx):
        hues = self.col["ball_hues"]
        h = hues[idx % len(hues)]
        if h == "white":
            return (0.97, 0.97, 0.97)
        return hsv(h, self.col["ball_sat"], self.col["ball_val"])

    def hue_t(self, t):
        return 360.0 * t / self.col["hue_period"]

    def ring_color(self, t, ang=0.0):
        m = self.st["ring_mode"]
        if m == "white":
            return WHITE
        base = self.st.get("ring_hue0", 278.0) + self.hue_t(t)
        if m == "rainbow":
            base -= ang
        elif m == "duo":  # two-colour gradient that flows around the ring (hue_period per cycle)
            ha, hb = self.st["duo_hues"]
            k = 0.5 + 0.5 * math.sin(math.radians(ang * 2) - 2 * math.pi * t / self.col["hue_period"])
            base = ha + ((hb - ha + 180) % 360 - 180) * k
        return mix(hsv(base, self.st["ring_sat"], self.st["ring_val"]), WHITE, self.ring_flash)

    def spike_color(self, t, ang, k):
        if self.st["spike_mode"] == "alt":  # long / short spikes in two own colours, gentle shimmer
            h = self.st["spike_hues"][k % 2] + 10.0 * math.sin(2 * math.pi * t / self.col["hue_period"] + k * 0.6)
            return mix(hsv(h, self.st.get("spike_sat", 0.8), self.st.get("spike_val", 1.0)), WHITE, self.ring_flash)
        if self.st["spike_mode"] == "per_slot":
            base = self.st.get("ring_hue0", 278.0) + self.hue_t(t) + 120.0 - k * 30.0
            return hsv(base, self.st["ring_sat"], self.st["ring_val"])
        return self.ring_color(t, ang)

    # ---------- static layers -------------------------------------------
    def _font(self, ctx, size, weight=cairo.FONT_WEIGHT_BOLD):
        ctx.select_font_face(self.txt.get("font", "Inter"), cairo.FONT_SLANT_NORMAL, weight)
        ctx.set_font_size(size)

    def _centered(self, ctx, text, y, size, rgba, weight=cairo.FONT_WEIGHT_BOLD, max_w=None):
        self._font(ctx, size, weight)
        ext = ctx.text_extents(text)
        if max_w and ext.width > max_w:  # shrink to fit, never clip
            size *= max_w / ext.width
            self._font(ctx, size, weight)
            ext = ctx.text_extents(text)
        ctx.set_source_rgba(*rgba)
        ctx.move_to(self.W / 2 - ext.width / 2 - ext.x_bearing, y - ext.height / 2 - ext.y_bearing)
        ctx.show_text(text)

    def _build_text_layer(self):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
        c = cairo.Context(s)
        if self.txt.get("title"):
            self._centered(c, self.txt["title"], self.H * self.txt["title_y_frac"],
                           self.W * self.txt["title_size_frac"], (1, 1, 1, 1), max_w=self.W * 0.9)
        if self.txt.get("bottom"):
            self._centered(c, self.txt["bottom"], self.H * self.txt["bottom_y_frac"],
                           self.W * self.txt["bottom_size_frac"], (1, 1, 1, 1),
                           weight=cairo.FONT_WEIGHT_NORMAL, max_w=self.W * 0.9)
        return s

    # ---------- drawing --------------------------------------------------
    def draw_ring(self, ctx, t):
        a, R = self.arena, self.R
        cx, cy = self.cx, self.cy
        rainbow = self.st["ring_mode"] in ("rainbow", "duo")
        for s, e in a.solid_arcs():
            if rainbow:
                step = 3.0
                ang = s
                while ang < e - 1e-6:
                    nxt = min(e, ang + step)
                    ctx.new_path()
                    ctx.arc(cx, cy, R * a.band_outer, math.radians(ang), math.radians(nxt + 0.3))
                    ctx.arc_negative(cx, cy, R * a.band_inner, math.radians(nxt + 0.3), math.radians(ang))
                    ctx.close_path()
                    ctx.set_source_rgb(*self.ring_color(t, (ang + nxt) / 2))
                    ctx.fill()
                    ang = nxt
            else:
                ctx.new_path()
                ctx.arc(cx, cy, R * a.band_outer, math.radians(s), math.radians(e))
                ctx.arc_negative(cx, cy, R * a.band_inner, math.radians(e), math.radians(s))
                ctx.close_path()
                ctx.set_source_rgb(*self.ring_color(t))
                ctx.fill()
        crystal = self.st.get("spike_style") == "crystal"
        for ang, p0, p1, p2, k in a.spikes:
            col = self.spike_color(t, ang, k)
            A, T, B = self.P(*p0), self.P(*p1), self.P(*p2)
            if crystal:
                # faceted two-tone spike: lit left facet, shaded right facet, bright ridge
                M = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
                for (q0, q1), shade in (((A, M), mix(col, WHITE, 0.35)), ((M, B), mix(col, (0, 0, 0), 0.35))):
                    ctx.new_path()
                    ctx.move_to(*q0)
                    ctx.line_to(*T)
                    ctx.line_to(*q1)
                    ctx.close_path()
                    ctx.set_source_rgb(*shade)
                    ctx.fill_preserve()
                    ctx.set_line_width(0.8)
                    ctx.stroke()  # hides the hairline seam between the facets
                ctx.new_path()
                ctx.move_to(*M)
                ctx.line_to(*T)
                ctx.set_line_width(max(1.0, self.R * 0.004))
                ctx.set_source_rgba(*mix(col, WHITE, 0.75), 0.9)
                ctx.stroke()
            else:
                ctx.new_path()
                ctx.move_to(*A)
                ctx.line_to(*T)
                ctx.line_to(*B)
                ctx.close_path()
                ctx.set_source_rgb(*col)
                ctx.fill()

    def draw_ball(self, ctx, x, y, color, glossy=True, glow=0.0):
        px, py = self.P(x, y)
        r = self.rb * self.R
        if glow > 0:
            g = cairo.RadialGradient(px, py, r * 0.6, px, py, r * 2.6)
            g.add_color_stop_rgba(0, *color, glow)
            g.add_color_stop_rgba(0.45, *color, glow * 0.35)
            g.add_color_stop_rgba(1, *color, 0)
            ctx.set_source(g)
            ctx.arc(px, py, r * 2.6, 0, 2 * math.pi)
            ctx.fill()
        if glossy:
            g = cairo.RadialGradient(px - r * 0.18, py - r * 0.22, r * 0.05, px, py, r)
            g.add_color_stop_rgb(0, *mix(color, WHITE, 0.62))
            g.add_color_stop_rgb(0.45, *color)
            g.add_color_stop_rgb(1, *mix(color, (0, 0, 0), 0.28))
            ctx.set_source(g)
            ctx.arc(px, py, r * 0.94, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_line_width(max(1.5, r * 0.11))
            ctx.set_source_rgba(*mix(color, WHITE, 0.7), 0.95)
            ctx.arc(px, py, r * 0.94, 0, 2 * math.pi)
            ctx.stroke()
        else:
            ctx.set_source_rgb(*color)
            ctx.arc(px, py, r, 0, 2 * math.pi)
            ctx.fill()

    def draw_corpse(self, ctx, x, y):
        px, py = self.P(x, y)
        r = self.rb * self.R
        if self.st["corpse_mode"] == "flat":
            ctx.set_source_rgb(0.53, 0.53, 0.53)
            ctx.arc(px, py, r, 0, 2 * math.pi)
            ctx.fill()
            return
        g = cairo.RadialGradient(px - r * 0.15, py - r * 0.2, r * 0.05, px, py, r)
        g.add_color_stop_rgb(0, 0.92, 0.92, 0.86)
        g.add_color_stop_rgb(0.5, 0.62, 0.62, 0.58)
        g.add_color_stop_rgb(1, 0.33, 0.33, 0.31)
        ctx.set_source(g)
        ctx.arc(px, py, r * 0.94, 0, 2 * math.pi)
        ctx.fill()
        ctx.set_line_width(max(1.5, r * 0.11))
        ctx.set_source_rgba(0.85, 0.85, 0.85, 0.95)
        ctx.arc(px, py, r * 0.94, 0, 2 * math.pi)
        ctx.stroke()

    def extend_trail(self, t, path):
        """Append this frame's sub-step positions to the persistent trail layer.
        A path may contain the end of a dying ball AND the start of the next one,
        so it is split by ball index (never connect a death point to the spawn)."""
        if not self.st["trails"] or not path:
            return
        runs = []
        for idx, x, y in path:
            if idx != self.last_idx:
                self.last_pt, self.last_idx = None, idx
                runs.append((idx, []))
            elif not runs:
                runs.append((idx, []))
            if self.last_pt is not None and not runs[-1][1]:
                runs[-1][1].append(self.last_pt)
            p = self.P(x, y)
            runs[-1][1].append(p)
            self.last_pt = p
        w = self.st["trail_width"] * self.R
        tc = self.tctx
        for idx, pts in runs:
            if len(pts) < 2:
                continue
            # pastel hue drifting along the path (time based) + per-ball offset
            c = hsv(self.hue_t(t) + idx * 47.0, self.st["trail_sat"], 1.0)
            core = mix(c, WHITE, self.st["trail_core"])
            for width, colr in ((w, c), (w * 0.42, core)):
                tc.new_path()
                tc.move_to(*pts[0])
                for q in pts[1:]:
                    tc.line_to(*q)
                tc.set_line_width(width)
                tc.set_source_rgb(*colr)
                tc.stroke()

    def burst(self, x, y, color, n, speed=(0.06, 0.5), life=(0.7, 1.5), grav=0.12, size=(0.008, 0.015)):
        for _ in range(n):
            a = self.rng.uniform(0, 2 * math.pi)
            s = self.rng.uniform(*speed)
            c = mix(color, WHITE, self.rng.uniform(0.0, 0.35))  # sparkle: some dots lighter
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, 0.0,
                                   self.rng.uniform(*life), c, self.rng.uniform(*size), grav])

    def shatter(self, t):
        a = self.arena
        arcs = a.solid_arcs()
        total = sum(e - s for s, e in arcs)
        n = int(self.st["particles_shatter"])
        for _ in range(n):
            u = self.rng.uniform(0, total)
            for s, e in arcs:
                if u <= e - s:
                    ang = s + u
                    break
                u -= e - s
            r = self.rng.uniform(a.spike_tip + 0.02, a.band_outer)
            x, y = r * math.cos(math.radians(ang)), r * math.sin(math.radians(ang))
            out = self.rng.uniform(0.3, 1.9)
            tang = self.rng.uniform(-0.25, 0.25)
            cr, sr = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            vx, vy = cr * out - sr * tang, sr * out + cr * tang
            col = self.ring_color(t, ang)
            col = mix(col, WHITE, self.rng.uniform(0.0, 0.3))
            self.particles.append([x, y, vx, vy, 0.0, self.rng.uniform(0.9, 1.8), col,
                                   self.rng.uniform(0.006, 0.013), 0.9])

    def step_particles(self, dt):
        alive = []
        for p in self.particles:
            p[4] += dt
            if p[4] >= p[5]:
                continue
            p[3] += p[8] * dt
            p[2] *= (1 - 1.6 * dt)   # drag -> the burst hangs as a cloud (refs)
            p[3] *= (1 - 1.6 * dt)
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            alive.append(p)
        self.particles = alive

    def draw_particles(self, ctx):
        for x, y, _, _, age, life, col, size, _ in self.particles:
            k = 1 - age / life
            px, py = self.P(x, y)
            s = max(1.2, size * self.R)
            ctx.set_source_rgba(*col, min(1.0, k * 1.4))
            ctx.rectangle(px - s / 2, py - s / 2, s, s)
            ctx.fill()

    # ---------- main -----------------------------------------------------
    # ---------- effects -----------------------------------------------
    def fx_events(self, kind, idx, ex, ey):
        st = self.st
        col = self.ball_color(idx)
        if kind == "bounce":
            if st.get("fx_shockwave"):
                self.waves.append([ex, ey, 0.0, col])
            if st.get("fx_corpse_flash") and self.corpses:
                d = [math.hypot(ex - cx, ey - cy) for cx, cy in self.corpses]
                j = min(range(len(d)), key=d.__getitem__)
                if d[j] < 2.3 * self.rb:
                    self.corpse_flash[j] = [0.0, col]
        elif kind == "death" and st.get("fx_ring_flash"):
            self.ring_flash = float(st["fx_ring_flash"])

    def fx_step(self, dt):
        for w in self.waves:
            w[2] += dt
        self.waves = [w for w in self.waves if w[2] < 0.42]
        for k in list(self.corpse_flash):
            self.corpse_flash[k][0] += dt
            if self.corpse_flash[k][0] > 0.45:
                del self.corpse_flash[k]
        self.ring_flash *= math.exp(-dt / 0.12)

    def draw_waves(self, ctx):
        r0 = self.rb * self.R
        for x, y, age, col in self.waves:
            k = age / 0.42
            e = 1 - (1 - k) ** 3  # ease-out: fast start, soft stop
            px, py = self.P(x, y)
            ctx.set_line_width(max(1.0, r0 * 0.35 * (1 - k)))
            ctx.set_source_rgba(*mix(col, WHITE, 0.35), 0.85 * (1 - k))
            ctx.arc(px, py, r0 * (1.1 + 2.6 * e), 0, 2 * math.pi)
            ctx.stroke()

    def draw_corpse_flashes(self, ctx):
        r = self.rb * self.R
        for j, (age, col) in self.corpse_flash.items():
            k = 1 - age / 0.45
            px, py = self.P(*self.corpses[j])
            g = cairo.RadialGradient(px, py, r * 0.2, px, py, r * 2.0)
            g.add_color_stop_rgba(0, *mix(col, WHITE, 0.3), 0.9 * k)
            g.add_color_stop_rgba(0.5, *col, 0.45 * k)
            g.add_color_stop_rgba(1, *col, 0)
            ctx.set_source(g)
            ctx.arc(px, py, r * 2.0, 0, 2 * math.pi)
            ctx.fill()

    def draw_tail(self, ctx, color):
        n = len(self.tail)
        r = self.rb * self.R
        for i, (x, y) in enumerate(self.tail[:-1]):
            k = (i + 1) / n
            px, py = self.P(x, y)
            ctx.set_source_rgba(*mix(color, WHITE, 0.15), 0.55 * k * k)
            ctx.arc(px, py, r * (0.25 + 0.65 * k), 0, 2 * math.pi)
            ctx.fill()

    def render_frame(self, i: int) -> bytes:
        t = (i + 1) / self.fps
        fr = self.sim.frames[i]
        for ev in self.ev_by_frame.get(i, []):
            kind, et, idx, ex, ey, _ = ev
            if kind == "death":
                self.corpses.append((ex, ey))
                self.burst(ex, ey, self.ball_color(idx), int(self.st["particles_death"]))
            elif kind == "escape":
                self.ring_alive = False
                self.shatter(t)
            self.fx_events(kind, idx, ex, ey)
        self.extend_trail(t, fr["path"])
        self.step_particles(1.0 / self.fps)
        self.fx_step(1.0 / self.fps)
        tail_len = int(self.st.get("fx_comet_tail", 0) * self.fps)
        if tail_len:
            if fr["ball"] is None or (self.tail and fr["idx"] != self.tail_idx):
                self.tail = []
            if fr["ball"] is not None:
                self.tail_idx = fr["idx"]
                # sub-step points give a smooth tail even at high speed
                self.tail += [(x, y) for bi, x, y in fr["path"][::2] if bi == fr["idx"]]
                self.tail = self.tail[-tail_len * max(1, len(fr["path"]) // 2):]

        ctx = self.ctx
        ctx.set_source_rgb(*[c / 255 for c in self.col["background"]])
        ctx.paint()
        wm = self.st.get("watermark")
        if wm:
            self._centered(ctx, wm, self.cy, self.W * 0.031, (0.2, 0.2, 0.2, 1))
        if self.st["trails"]:
            ctx.set_source_surface(self.trail, 0, 0)
            ctx.paint()
        for x, y in self.corpses:
            self.draw_corpse(ctx, x, y)
        self.draw_corpse_flashes(ctx)
        if self.ring_alive:
            self.draw_ring(ctx, t)
        self.draw_particles(ctx)
        self.draw_waves(ctx)
        if fr["ball"] is not None and len(self.tail) > 1:
            self.draw_tail(ctx, self.ball_color(fr["idx"]))
        if fr["ball"] is not None:
            glossy = self.st["ball_mode"] == "glossy"
            self.draw_ball(ctx, *fr["ball"], self.ball_color(fr["idx"]), glossy=glossy,
                           glow=self.st["ball_glow"] if glossy else 0.0)
        ctx.set_source_surface(self.static_text, 0, 0)
        ctx.paint()
        self.surface.flush()
        return bytes(self.surface.get_data())
