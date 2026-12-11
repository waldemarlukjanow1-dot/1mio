"""Full 3D ball-parkour film (~47 s, 1080x1920, 60 fps) on the course from course3d.

Builds on the probe renderer (render3d: shaders, mesh helpers, bloom) and adds:
  * flat "2D" moments: orthographic side / top cameras with a slab cut (nothing between camera and
    ball can hide it) - hard cuts between 3D chase shots and 2D shots,
  * a matte ceramic ball with crisp, anti-aliased rings (little reflection, readable spin),
  * lifts with moving pushers, several blades, two loops, a zig-zag wall, three jumps,
  * quiet sound design (no loud hits, gentle landing), no text in the picture,
  * whip pan back to the first frame -> seamless loop.
"""
from __future__ import annotations

import colorsys
import math
import os
import subprocess
import tempfile
from pathlib import Path

import moderngl
import numpy as np

from butterfly.parkour import course3d as C
from butterfly.parkour import render3d as R3
from butterfly.parkour import track3d as T3
from butterfly.parkour.render3d import (MeshData, _vert, circle_profile, cylinder, ease, look_at, ortho,
                                        perspective, rodrigues, smoothstep, sphere, sweep, torus_arc)
from butterfly.satisfy.common import FPS, H, SR, W, Mixer, glass_tick, major_hz, thunk, tick, whoosh

WHIP = 36
FOVY = 52.0
ASPECT = W / H
PH0 = 30.0

FS = R3.FS.replace(
    """  } else if (u_mode == 2) {                  // ball: chrome with two coloured bands (shows rotation)
    vec3 o = u_ballrot * normalize(v_obj);
    float band = smoothstep(0.20, 0.16, abs(o.y)) ;
    float band2 = smoothstep(0.12, 0.08, abs(o.x));
    base = mix(vec3(0.95,0.95,1.0), vec3(1.0,0.25,0.55), band);
    base = mix(base, vec3(0.2,0.9,1.0), band2 * (1.0 - band));
    metal = mix(1.0, 0.35, max(band, band2));""",
    """  } else if (u_mode == 2) {                  // ball: matte ceramic, crisp rings + coral cap (spin readable)
    vec3 o = u_ballrot * normalize(v_obj);
    float aa = 1.5 * fwidth(o.y) + 1e-4;
    float r1 = 1.0 - smoothstep(0.045 - aa, 0.045 + aa, abs(o.y));
    float r2 = 1.0 - smoothstep(0.03 - aa, 0.03 + aa, abs(o.x));
    float r3 = 1.0 - smoothstep(0.03 - aa, 0.03 + aa, abs(o.z));
    float cap = smoothstep(0.80 - aa, 0.80 + aa, o.y);
    base = vec3(0.90, 0.90, 0.92);
    base = mix(base, vec3(1.0, 0.42, 0.33), cap);
    base = mix(base, vec3(0.10, 0.12, 0.22), max(r1, max(r2, r3)));
    metal = 0.0;""")
FS = FS.replace("  vec3 diff = base * (ndl * sh * sunc + hemi);",
                "  if (u_mode == 2) hemi = base * 0.0 + vec3(0.30, 0.28, 0.34) * (0.6 + 0.4 * N.y);\n"
                "  vec3 diff = base * (ndl * sh * sunc + hemi);")
FS = FS.replace("vec3 col = mix(diff, refl * base, metal) + spec + refl * mix(0.04, 1.0, fres) * gloss * (1.0 - metal) ;",
                "vec3 col = mix(diff, refl * base, metal) + spec + refl * mix(0.04, 1.0, fres) * gloss * (1.0 - metal) * u_reflect;")
FS = FS.replace("uniform mat3 u_ballrot;", "uniform mat3 u_ballrot; uniform float u_reflect;")
assert "u_reflect;" in FS and "ceramic" in FS


NEON = {
    "ball_base": (0.90, 0.90, 0.92), "ball_cap": (1.0, 0.42, 0.33), "ball_ring": (0.10, 0.12, 0.22),
    "ball_fill": (0.30, 0.28, 0.34),
    "env_lo": (0.05, 0.02, 0.10), "env_hi": (0.20, 0.06, 0.32), "env_band": (1.0, 0.35, 0.75),
    "env_top": (0.25, 0.85, 1.0), "env_strip": (0.3, 0.9, 1.0),
    "floor": (0.025, 0.02, 0.04), "grid": (0.45, 0.15, 0.75), "grid5": (0.2, 0.8, 1.0),
    "sun_col": (1.0, 0.93, 0.85), "sun_dir": (-0.35, -1.0, -0.25),
    "sky_top": (0.03, 0.01, 0.07), "sky_mid": (0.16, 0.04, 0.24), "sky_hor": (0.45, 0.10, 0.40),
    "fog": (0.10, 0.03, 0.14),
    "track": (0.16, 0.17, 0.22), "shell": (0.08, 0.08, 0.11), "rib": (0.35, 0.36, 0.45), "sup": (0.12, 0.12, 0.16),
    "chain": (0.4, 0.4, 0.45), "pusher": (1.0, 0.55, 0.15), "cup": (1.0, 0.66, 0.16),
    "neon_hues": [0.50, 0.80, 0.05], "neon_span": 0.18, "neon_sat": 0.85, "neon_emit": 2.4, "arch_shift": 0.4,
    "spark_hues": [0.12, 0.52, 0.9, 0.14], "track_metal": 0.85,
}
SUNSET = dict(NEON, **{
    "ball_base": (0.07, 0.09, 0.17), "ball_cap": (0.15, 0.80, 0.75), "ball_ring": (1.0, 0.74, 0.30),
    "ball_fill": (0.55, 0.45, 0.42),
    "env_lo": (0.22, 0.09, 0.08), "env_hi": (0.30, 0.20, 0.40), "env_band": (1.0, 0.55, 0.25),
    "env_top": (1.0, 0.85, 0.60), "env_strip": (1.0, 0.75, 0.50),
    "floor": (0.09, 0.05, 0.045), "grid": (0.75, 0.35, 0.15), "grid5": (1.0, 0.70, 0.35),
    "sun_col": (1.0, 0.80, 0.60), "sun_dir": (-0.62, -0.68, -0.38),
    "sky_top": (0.09, 0.06, 0.20), "sky_mid": (0.55, 0.20, 0.28), "sky_hor": (0.95, 0.45, 0.20),
    "fog": (0.42, 0.18, 0.16),
    "track": (0.72, 0.69, 0.67), "shell": (0.32, 0.27, 0.27), "rib": (0.85, 0.62, 0.35), "sup": (0.20, 0.13, 0.13),
    "chain": (0.55, 0.5, 0.45), "pusher": (0.2, 0.9, 0.85), "cup": (0.25, 0.85, 0.80),
    "neon_hues": [0.48, 0.42, 0.53], "neon_span": 0.06, "neon_sat": 0.75, "neon_emit": 2.0, "arch_shift": -0.37,
    "spark_hues": [0.11, 0.48, 0.13, 0.08], "track_metal": 0.35,
})
TH = NEON


def _v3(c):
    return "vec3(%.3f, %.3f, %.3f)" % tuple(c)


def shaders(th):
    """Fragment + sky shader for a theme (literal colour swaps on the tested probe shaders)."""
    fs = FS
    for a, b in (("vec3(0.90, 0.90, 0.92)", _v3(th["ball_base"])), ("vec3(1.0, 0.42, 0.33)", _v3(th["ball_cap"])),
                 ("vec3(0.10, 0.12, 0.22)", _v3(th["ball_ring"])), ("vec3(0.30, 0.28, 0.34)", _v3(th["ball_fill"])),
                 ("vec3(0.05,0.02,0.10), vec3(0.20,0.06,0.32)", _v3(th["env_lo"]) + ", " + _v3(th["env_hi"])),
                 ("vec3(1.0,0.35,0.75) * 1.6", _v3(th["env_band"]) + " * 1.6"),
                 ("vec3(0.25,0.85,1.0) * 3.0", _v3(th["env_top"]) + " * 3.0"),
                 ("vec3(0.3,0.9,1.0) * 2.2", _v3(th["env_strip"]) + " * 2.2"),
                 ("base = vec3(0.025, 0.02, 0.04);", "base = " + _v3(th["floor"]) + ";"),
                 ("vec3(0.45,0.15,0.75) * line * 0.6 + vec3(0.2,0.8,1.0) * line5 * 0.9",
                  _v3(th["grid"]) + " * line * 0.6 + " + _v3(th["grid5"]) + " * line5 * 0.9"),
                 ("vec3(1.0, 0.93, 0.85) * 1.5", _v3(th["sun_col"]) + " * 1.5")):
        assert a in fs, a
        fs = fs.replace(a, b)
    sky = R3.FS_SKY
    a = "vec3 top = vec3(0.03,0.01,0.07), mid = vec3(0.16,0.04,0.24), hor = vec3(0.45,0.10,0.40);"
    assert a in sky
    sky = sky.replace(a, "vec3 top = %s, mid = %s, hor = %s;" % (_v3(th["sky_top"]), _v3(th["sky_mid"]), _v3(th["sky_hor"])))
    return fs, sky


def hsv(h, s=0.85, v=1.0):
    return np.array(colorsys.hsv_to_rgb(h % 1.0, s, v))


# ----------------------------------------------------------------------------- scene / physics data
class Scene:
    def __init__(self, spec=None):
        spec = spec or {}
        self.c = C.build_course(spec.get("course", C.COURSE), spec.get("start", C.START), spec.get("v0", C.V0))
        c = self.c
        rec = c["rec"]
        self.rt = np.array([r[0] for r in rec])
        self.rp = np.array([r[1] for r in rec])
        self.rv = np.array([r[2] for r in rec])
        self.ron = np.array([r[3] for r in rec])
        self.ru = np.array([r[5] for r in rec])
        self.rail = np.array([r[6] for r in rec])
        rots = np.empty((len(rec), 3, 3))
        Rm, w = np.eye(3), np.zeros(3)
        for k in range(len(rec)):
            rots[k] = Rm
            on_floor = (not self.ron[k]) and self.rt[k] > c["t_rim"] and abs(self.rv[k][1]) < 0.05
            if self.ron[k] or on_floor:
                w = np.cross(self.ru[k], self.rv[k]) / T3.BALL_R
            Rm = rodrigues(w, np.linalg.norm(w) * T3.SIM_DT) @ Rm
        self.rots = rots
        ev = c["events"]
        self.ev = ev
        self.launch = [e[0] for e in ev if e[1] == "launch"]
        self.land = [e[0] for e in ev if e[1] == "land"]
        self.t_rim = c["t_rim"]
        self.t_cup = next(e[0] for e in ev if e[1] in ("cup_wall", "cup_floor"))
        self.cup = c["cup"]
        self.blades = c["blades"]

        def first(name, after=0.0):
            return next(e[0] for e in ev if e[1] == name and e[0] >= after)
        self.first = first
        # lifts: pusher phase so that one pusher sits right behind the carried ball
        self.lifts = []
        for ri, r in enumerate(c["rails"]):
            idx = [i for i, tg in enumerate(r["tags"]) if tg == "lift"]
            if not idx:
                continue
            sel = (self.rail == ri) & self.ron
            s_lo, s_hi = r["s"][idx[0]], r["s"][idx[-1]]
            # time when the ball is first carried (speed == V_LIFT)
            tt = self.rt[sel]
            vv = np.linalg.norm(self.rv[sel], axis=1)
            sv = np.array([rec_[4] for rec_, m in zip(rec, sel) if m])
            carried = np.where((sv > s_lo) & (sv < s_hi) & (np.abs(vv - C.V_LIFT) < 1e-6))[0]
            if len(carried):
                t_c, s_c = tt[carried[0]], sv[carried[0]]
            else:
                t_c, s_c = tt[0], s_lo
            self.lifts.append({"rail": ri, "s_lo": s_lo, "s_hi": s_hi, "t_c": t_c, "s_c": s_c})

    def state(self, s):
        k = int(np.clip(np.searchsorted(self.rt, s) - 1, 0, len(self.rt) - 2))
        u = min(max((s - self.rt[k]) / max(1e-9, self.rt[k + 1] - self.rt[k]), 0.0), 1.0)
        return self.rp[k] * (1 - u) + self.rp[k + 1] * u, self.rots[k], self.rv[k]

    @staticmethod
    def blade_angle(b, s):
        return 0.95 * math.sin(2.4 * (s - b["phase"]))


def rail_point(r, s):
    i = int(np.clip(np.searchsorted(r["s"], s), 0, len(r["s"]) - 1))
    return r["P"][i], r["T"][i], r["U"][i]


# ----------------------------------------------------------------------------- static geometry
def build_static(sc: Scene):
    c = sc.c
    out = {k: MeshData() for k in ("track", "shell", "neon", "ribs", "sup", "cup", "rim", "floor", "chain")}
    rc = 0.19
    allP = np.vstack([r["P"][::6] for r in c["rails"]])
    hue0 = TH["neon_hues"]
    for ri, r in enumerate(c["rails"]):
        step = 4
        P, Tt, U = r["P"][::step], r["T"][::step], r["U"][::step]
        n = len(P)
        Rv = np.cross(Tt, U)
        centres = P + U * (rc - T3.BALL_R)
        frames = list(zip(Rv, U))
        prof = []
        for j in range(15):
            ph = math.radians(PH0 + (180 - 2 * PH0) * j / 14)
            prof.append((rc * math.cos(ph), -rc * math.sin(ph), -math.cos(ph), math.sin(ph)))
        sweep(out["track"], centres, frames, prof, lambda k: np.array(TH["track"]), 0.0)
        sweep(out["shell"], centres, frames, [(a * 1.12, b * 1.12, -na, -nb) for a, b, na, nb in prof],
              lambda k: np.array(TH["shell"]), 0.0)
        for side in (PH0, 180 - PH0):
            ph = math.radians(side)
            lip = centres + rc * 1.06 * (math.cos(ph) * Rv - math.sin(ph) * U)
            sweep(out["neon"], lip, frames, circle_profile(0.024, 8),
                  lambda k, ri=ri: hsv(hue0[ri % len(hue0)] + TH["neon_span"] * k / n, TH["neon_sat"]),
                  TH["neon_emit"], closed=True)
        for sv in np.arange(0.5, r["s"][-1] - 0.2, 0.5):
            p, t, u = rail_point(r, sv)
            cc = p + u * (rc - T3.BALL_R)
            R_ = np.cross(t, u)
            pts, frs = [], []
            for j in range(17):
                ph = math.radians(PH0 + (180 - 2 * PH0) * j / 16)
                d = math.cos(ph) * R_ - math.sin(ph) * u
                pts.append(cc + d * rc * 1.16)
                frs.append((d, t))
            sweep(out["ribs"], pts, frs, circle_profile(0.017, 6), lambda k: np.array(TH["rib"]), 0.25, closed=True)
        # supports (skip if another part of the track is below)
        last = -9.0
        for i in range(0, len(r["P"]), 10):
            if r["tags"][i] in ("loop", "loop2") or r["U"][i][1] < 0.6 or r["s"][i] - last < 1.8:
                continue
            top = r["P"][i] - r["U"][i] * (T3.BALL_R + 0.24)
            d_h = np.hypot(allP[:, 0] - top[0], allP[:, 2] - top[2])
            if np.any((d_h < 0.45) & (allP[:, 1] < top[1] - 0.3)):
                continue
            cylinder(out["sup"], top, [top[0], 0.0, top[2]], 0.04, np.array(TH["sup"]))
            last = r["s"][i]
        # loop support legs
        for tg in ("loop", "loop2"):
            li = [i for i, t_ in enumerate(r["tags"]) if t_ == tg]
            if li:
                q0 = r["P"][li[0]] - r["U"][li[0]] * 0.4
                q1 = r["P"][li[-1]] - r["U"][li[-1]] * 0.4
                for q in (q0, q1):
                    cylinder(out["sup"], q, [q[0], 0, q[2]], 0.05, np.array(TH["sup"]))
        # lift chain rail (bottom of the trough)
        li = [i for i, tg in enumerate(r["tags"]) if tg == "lift"]
        if li:
            seg = slice(li[0], li[-1] + 1, 4)
            cp = r["P"][seg] - r["U"][seg] * (T3.BALL_R - 0.015)
            sweep(out["chain"], cp, list(zip(np.cross(r["T"][seg], r["U"][seg]), r["U"][seg])),
                  circle_profile(0.012, 6), lambda k: np.array(TH["chain"]), 0.0, closed=True)
        # neon arches at key entries
        marks = []
        for i in range(1, len(r["tags"])):
            if r["tags"][i] != r["tags"][i - 1] and r["tags"][i] in ("helix", "loop", "loop2", "lift", "zig", "blade"):
                marks.append((r["s"][i] - 0.3, r["tags"][i]))
        marks.append((r["s"][-1] - 0.05, "lip"))
        seen = set()
        for sv, tg in marks:
            if (tg in seen and tg != "lip") or sv < 0:
                continue
            seen.add(tg)
            p, t, u = rail_point(r, sv)
            torus_arc(out["neon"], p, np.cross(t, u), u, t, 0.48, 0.03, hsv(hue0[ri % len(hue0)] + TH["arch_shift"]), 2.8)
    # cup
    cx, cy, cz = sc.cup
    rim_y, floor_y = cy, cy - T3.CUP_DEPTH
    rin, rout = T3.CUP_R_IN, T3.CUP_R_IN + 0.06
    gold = np.array(TH["cup"])
    for r_, nrm in ((rout, 1), (rin, -1)):
        verts, idx = [], []
        for j in range(65):
            a = 2 * math.pi * j / 64
            d = np.array([math.cos(a), 0, math.sin(a)])
            for y in (floor_y - (0.06 if nrm > 0 else 0), rim_y):
                verts.append(_vert(np.array([cx, y, cz]) + d * r_, d * nrm, gold, 0.0))
        for j in range(64):
            a, b, c2, d2 = 2 * j, 2 * j + 1, 2 * j + 2, 2 * j + 3
            idx += [a, c2, b, b, c2, d2]
        out["cup"].add(verts, idx)
    verts = [_vert(np.array([cx, floor_y, cz]), np.array([0, 1.0, 0]), gold * 0.5, 0.0)]
    for j in range(65):
        a = 2 * math.pi * j / 64
        verts.append(_vert(np.array([cx + rin * math.cos(a), floor_y, cz + rin * math.sin(a)]), np.array([0, 1.0, 0]), gold * 0.5, 0.0))
    out["cup"].add(verts, [x for j in range(64) for x in (0, j + 1, j + 2)])
    cylinder(out["sup"], [cx, floor_y - 0.06, cz], [cx, 0, cz], 0.12, np.array(TH["sup"]))
    pts, frs = [], []
    for j in range(65):
        a = 2 * math.pi * j / 64
        d = np.array([math.cos(a), 0, math.sin(a)])
        pts.append(np.array([cx, rim_y, cz]) + d * (rin + 0.03))
        frs.append((d, np.array([0, 1.0, 0])))
    sweep(out["rim"], pts, frs, circle_profile(0.03, 8), lambda k: gold, 2.2, closed=True)
    F = 120
    out["floor"].add([_vert(np.array([x, 0, z]), np.array([0, 1.0, 0]), np.array(TH["floor"]), 0.0)
                      for x, z in ((-F, -F), (F, -F), (-F, F), (F, F))], [0, 2, 1, 1, 2, 3])
    return out


def pusher_mesh():
    md = MeshData()
    cylinder(md, [0, 0, -0.03], [0, 0, 0.03], 0.05, np.array(TH["pusher"]), emit=1.2, n=10)
    return md


# ----------------------------------------------------------------------------- camera director
class Shot:
    def __init__(self, t0, kind, **kw):
        self.t0, self.kind, self.kw = t0, kind, kw


def make_shots(sc: Scene):
    f = sc.first
    L1, L2, L3 = sc.launch
    D1, D2 = sc.land
    blade0 = sc.blades[0]["t_pass"]
    gaunt = [b["t_pass"] for b in sc.blades[1:]]
    lift1 = f("enter_lift")
    lift2 = f("enter_lift", lift1 + 3)
    zig = f("enter_zig")
    loop1 = f("enter_loop")
    loop2 = f("enter_loop2")
    helix = f("enter_helix")
    shots = [
        Shot(0.0, "hook"),                                  # hook: blade swings in right away
        Shot(blade0 + 0.3, "chase"),
        Shot(helix + 1.3, "top"),                           # 2D: helix from above
        Shot(L1 - 0.55, "side", h=1.75, axis="flight", flight=0),  # 2D: jump 1 from the side
        Shot(D1 + 0.35, "side", h=2.05, axis="loop", tag="loop", rail=1, fixed=True),  # 2D loop
        Shot(loop1 + 1.55, "chase"),
        Shot(lift1 + 0.4, "low"),
        Shot(lift1 + 2.4, "side", h=1.7, axis="track"),     # 2D: lift climbing
        Shot(zig - 0.2, "side", h=2.1, axis="track"),       # 2D: zig-zag wall
        Shot(L2 - 0.35, "chase"),
        Shot(gaunt[0] - 0.9, "low"),                         # blade gauntlet
        Shot(gaunt[-1] + 0.5, "chase"),
        Shot(lift2 + 1.0, "wide"),
        Shot(lift2 + 4.2, "chase"),
        Shot(loop2 - 0.25, "side", h=1.95, axis="loop", tag="loop2", rail=2, fixed=True),  # 2D loop 2
        Shot(loop2 + 1.45, "chase"),
        Shot(L3 - 0.45, "jump"),
        Shot(sc.t_cup + 0.35, "cup"),
    ]
    return shots


def make_shots_sunset(sc: Scene):
    f = sc.first
    L1, L2, L3 = sc.launch
    D1, D2 = sc.land
    pair = [b["t_pass"] for b in sc.blades[:2]]
    gaunt = [b["t_pass"] for b in sc.blades[2:]]
    lift1 = f("enter_lift")
    lift2 = f("enter_lift", lift1 + 3)
    loop1, loop2 = f("enter_loop"), f("enter_loop2")
    helix = f("enter_helix")
    return [
        Shot(0.0, "side", h=1.9, axis="track"),              # 2D hook: racing at the kicker, jump in 1 s
        Shot(D1 + 0.12, "hook", b=0),                        # blade pair from the front
        Shot(pair[-1] + 0.3, "chase"),
        Shot(loop1 - 0.2, "side", h=2.05, axis="loop", tag="loop", rail=1, fixed=True),   # 2D double loop
        Shot(loop2 - 0.1, "side", h=1.95, axis="loop", tag="loop2", rail=1, fixed=True),
        Shot(loop2 + 1.4, "chase"),
        Shot(lift1 + 0.3, "low"),
        Shot(lift1 + 2.4, "side", h=1.7, axis="track"),     # 2D lift
        Shot(helix + 0.2, "chase"),
        Shot(helix + 2.6, "top"),                            # 2D spiral from above
        Shot(L2 - 0.6, "side", h=1.9, axis="flight"),        # 2D big gap jump
        Shot(D2 + 0.3, "chase"),
        Shot(gaunt[0] - 0.9, "low"),                         # 4-blade gauntlet
        Shot(gaunt[-1] + 0.45, "chase"),
        Shot(lift2 + 0.8, "wide"),
        Shot(lift2 + 3.2, "chase"),
        Shot(L3 - 0.45, "jump"),
        Shot(sc.t_cup + 0.35, "cup"),
    ]


VARIANTS = {
    "neon_gauntlet": {"course": C.COURSE, "start": C.START, "v0": C.V0, "theme": NEON, "shots": make_shots,
                      "slow": lambda sc: [(sc.launch[0] - 0.05, sc.land[0], 0.65), (sc.launch[2] - 0.05, sc.t_rim + 0.06, 0.5)]},
    "sunset_sprint": {"course": C.COURSE_SUNSET, "start": C.START_SUNSET, "v0": C.V0_SUNSET, "theme": SUNSET,
                      "shots": make_shots_sunset,
                      "slow": lambda sc: [(sc.launch[1] - 0.05, sc.land[1], 0.65), (sc.launch[2] - 0.05, sc.t_rim + 0.06, 0.5)]},
}


# ----------------------------------------------------------------------------- renderer
class Film:
    def __init__(self, variant="neon_gauntlet"):
        global TH
        self.variant = VARIANTS[variant]
        TH = self.variant["theme"]
        self.sc = Scene(self.variant)
        sc = self.sc
        fs, fs_sky = shaders(TH)
        ctx = self.ctx = moderngl.create_standalone_context(backend="egl")
        ctx.enable(moderngl.DEPTH_TEST | moderngl.PROGRAM_POINT_SIZE)
        self.prog = ctx.program(vertex_shader=R3.VS, fragment_shader=fs)
        self.sprog = ctx.program(vertex_shader=R3.VS_SHADOW, fragment_shader=R3.FS_SHADOW)
        self.pprog = ctx.program(vertex_shader=R3.VS_PTS, fragment_shader=R3.FS_PTS)
        progs = {"sky": fs_sky, "bright": R3.FS_BRIGHT, "blur": R3.FS_BLUR, "final": R3.FS_FINAL}
        quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32).tobytes())
        self.qp, self.quads = {}, {}
        for k, fs in progs.items():
            self.qp[k] = ctx.program(vertex_shader=R3.VS_QUAD, fragment_shader=fs)
            self.quads[k] = ctx.vertex_array(self.qp[k], [(quad, "2f", "in_pos")])
        self.meshes = {}
        for name, md in build_static(sc).items():
            self._upload(name, md)
        ball = MeshData()
        sphere(ball, T3.BALL_R, np.array([1, 1, 1.0]), nu=96, nv=64)
        self._upload("ball", ball)
        bm, be = R3.blade_mesh()
        self._upload("blade", bm)
        self._upload("blade_edge", be)
        self._upload("pusher", pusher_mesh())
        self.msfbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((W, H), 4, samples=4, dtype="f2")],
                                     depth_attachment=ctx.depth_renderbuffer((W, H), samples=4))
        self.hdr = ctx.texture((W, H), 4, dtype="f2")
        self.hdr.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.hdr_fbo = ctx.framebuffer(color_attachments=[self.hdr])
        self.small = []
        for div in (4, 8):
            ts = [ctx.texture((W // div, H // div), 4, dtype="f2") for _ in range(2)]
            for t_ in ts:
                t_.filter = (moderngl.LINEAR, moderngl.LINEAR)
                t_.repeat_x = t_.repeat_y = False
            self.small.append((ts, [ctx.framebuffer(color_attachments=[t_]) for t_ in ts], div))
        self.out_fbo = ctx.framebuffer(color_attachments=[ctx.texture((W, H), 4)])
        self.shadow_tex = ctx.depth_texture((4096, 4096))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.pts_buf = ctx.buffer(reserve=4 * 7 * 400)
        self.pts_vao = ctx.vertex_array(self.pprog, [(self.pts_buf, "3f 3f 1f", "in_pos", "in_col", "in_size")])
        allp = np.vstack([r["P"] for r in sc.c["rails"]] + [sc.cup[None, :], [[sc.cup[0], 0, sc.cup[2]]]])
        ctr = (allp.min(0) + allp.max(0)) / 2
        self.sun = np.array(TH["sun_dir"], float)
        self.sun /= np.linalg.norm(self.sun)
        ext = np.linalg.norm(allp.max(0) - allp.min(0)) / 2 + 1
        self.light = ortho(-ext, ext, -ext, ext, 1, 2 * ext + 40) @ look_at(ctr - self.sun * (ext + 20), ctr)
        # timing
        self.slow = self.variant["slow"](sc)
        self.smap = self._time_map()
        self.v_cup = float(np.interp(sc.t_cup, self.smap, np.arange(len(self.smap)) / FPS))
        self.n_act = int((self.v_cup + 1.6) * FPS)
        self.n_frames = self.n_act + WHIP
        self.smap = self.smap[: self.n_act]
        self.cams = self._camera()
        self.sparks = R3.Renderer._make_sparks(self, n=110)
        rng = np.random.default_rng(4)
        self.sparks = [(v0, hsv(rng.choice(TH["spark_hues"]), 0.7), sz, dl) for v0, _, sz, dl in self.sparks]

    def _upload(self, name, md):
        v, i = md.arrays()
        vbo, ibo = self.ctx.buffer(v.tobytes()), self.ctx.buffer(i.tobytes())
        self.meshes[name] = (
            self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 3f 1f", "in_pos", "in_norm", "in_col", "in_emit")], ibo),
            self.ctx.vertex_array(self.sprog, [(vbo, "3f 28x", "in_pos")], ibo))

    def _time_map(self):
        def speed(s):
            sp = 1.0
            for a, b, f in self.slow:
                if a - 0.15 <= s < a:
                    sp = min(sp, 1 - (1 - f) * ease((s - a + 0.15) / 0.15))
                elif a <= s < b:
                    sp = min(sp, f)
                elif b <= s < b + 0.2:
                    sp = min(sp, f + (1 - f) * ease((s - b) / 0.2))
            return sp
        out, s = [], 0.0
        for _ in range(int(60 * FPS)):
            out.append(s)
            s += speed(s) / FPS
        return np.array(out)

    # ------------------------------------------------------------------ camera
    def _camera(self):
        sc = self.sc
        shots = self.variant["shots"](sc)
        n = self.n_act
        eyes, tgts, hs, kinds = np.zeros((n, 3)), np.zeros((n, 3)), np.zeros(n), []
        seg_id = np.zeros(n, int)
        rails = sc.c["rails"]
        cupv = sc.cup
        l3 = rails[-1]["P"][-1]
        fl = cupv - l3
        fl[1] = 0
        fl /= np.linalg.norm(fl)
        side3 = np.cross(fl, [0, 1.0, 0])
        for f in range(n):
            s = self.smap[f]
            si = max(i for i, sh in enumerate(shots) if sh.t0 <= s)
            sh = shots[si]
            seg_id[f] = si
            bp, _, vel = sc.state(s)
            k = int(np.clip(np.searchsorted(sc.rt, s), 0, len(sc.rt) - 1))
            # horizontal travel direction (smoothed by looking 0.25 s ahead)
            ahead, _, _ = sc.state(s + 0.25)
            behind, _, _ = sc.state(max(0.0, s - 0.25))
            t_ = ahead - behind
            t_[1] = 0
            t_ = t_ / (np.linalg.norm(t_) + 1e-9) if np.linalg.norm(t_) > 1e-4 else np.array([1.0, 0, 0])
            r_ = np.cross(t_, [0, 1.0, 0])
            trail, _, _ = sc.state(max(0.0, s - 0.42))
            if s < 0.42:
                trail = bp - t_ * 1.6
            kind, h = sh.kind, 0.0
            if kind == "chase":
                e, g = trail + np.array([0, 0.95, 0]) + r_ * 0.45, bp + t_ * 1.0 - np.array([0, 0.2, 0])
            elif kind == "low":
                e, g = bp - t_ * 1.05 + np.array([0, 0.45, 0]) + r_ * 0.15, bp + t_ * 1.6 + np.array([0, 0.28, 0])
            elif kind == "wide":
                e, g = bp + r_ * 2.0 - t_ * 0.9 + np.array([0, 0.6, 0]), bp + t_ * 0.4
            elif kind == "hook":
                b0 = sc.blades[sh.kw.get("b", 0)]
                bt = b0["T"] / np.linalg.norm(b0["T"])
                bs = np.cross(bt, [0, 1.0, 0])
                e = b0["P"] + bt * 3.1 + np.array([0, 0.85, 0]) + bs * 0.5
                g = b0["P"] - bt * 0.8 + np.array([0, 0.45, 0])
            elif kind == "jump":
                e, g = bp - fl * 2.1 + side3 * 0.6 + np.array([0, 0.95, 0]), bp * 0.5 + cupv * 0.5
            elif kind == "cup":
                a = (s - sc.t_cup) * 0.22
                rel = rodrigues(np.array([0, 1.0, 0]), a) @ (side3 * 1.9 + np.array([0, 1.15, 0]) - fl * 0.9)
                e, g = cupv + rel, cupv + np.array([0, -0.1, 0])
            elif kind == "top":
                h = 2.0
                e, g = bp + np.array([0, 6.0, 0]), bp
            else:  # side (orthographic "2D")
                h = sh.kw["h"]
                d = sh.kw.get("_d")
                if d is None:
                    if sh.kw["axis"] == "loop":
                        r = rails[sh.kw["rail"]]
                        li = [i for i, tg in enumerate(r["tags"]) if tg == sh.kw["tag"]]
                        d = np.cross(r["T"][li[0]], r["U"][li[0]])
                        sh.kw["_c"] = r["P"][li].mean(0)
                    elif sh.kw["axis"] == "flight":
                        d = np.cross(sc.rv[k] * np.array([1, 0, 1.0]), [0, 1.0, 0])
                    else:
                        d = np.cross(t_, [0, 1.0, 0])
                    d[1] = 0
                    d /= np.linalg.norm(d)
                    sh.kw["_d"] = d
                g = sh.kw["_c"] if sh.kw.get("fixed") else bp
                e = g - d * 8.0
            eyes[f], tgts[f], hs[f] = e, g, h
            kinds.append(kind)
        # smooth inside each shot only (hard cuts between shots)
        for arr, sig in ((eyes, 10), (tgts, 6)):
            for si in np.unique(seg_id):
                idx = np.where(seg_id == si)[0]
                kk = np.exp(-0.5 * (np.arange(-3 * sig, 3 * sig + 1) / sig) ** 2)
                kk /= kk.sum()
                for d in range(3):
                    arr[idx, d] = np.convolve(np.pad(arr[idx, d], 3 * sig, mode="edge"), kk, "valid")
        # side/top: eye = target - d*8 exactly after smoothing (keeps the ortho direction fixed)
        for f in range(n):
            if kinds[f] in ("side", "top"):
                dvec = eyes[f] - tgts[f]
                if kinds[f] == "top":
                    eyes[f] = tgts[f] + np.array([0, 6.0, 0])
        return eyes, tgts, hs, kinds

    # ------------------------------------------------------------------ drawing
    _set = R3.Renderer._set
    post = R3.Renderer.post

    def render_hdr(self, s, eye, tgt, h, kind, t_video, fx=True):
        sc, ctx = self.sc, self.ctx
        bp, brot, _ = sc.state(s)
        Mball = np.eye(4, dtype=np.float32)
        Mball[:3, 3] = bp
        objs = [("floor", np.eye(4), 1, 0.0, 0.3, 1.0), ("track", np.eye(4), 0, TH["track_metal"], 0.85, 1.0),
                ("shell", np.eye(4), 0, 0.6, 0.5, 1.0), ("ribs", np.eye(4), 0, 0.6, 0.6, 1.0),
                ("sup", np.eye(4), 0, 0.7, 0.5, 1.0), ("chain", np.eye(4), 0, 0.8, 0.6, 1.0),
                ("neon", np.eye(4), 0, 0.0, 0.9, 1.0), ("cup", np.eye(4), 0, 0.55, 0.9, 1.0),
                ("rim", np.eye(4), 3, 0.0, 0.9, 1.0), ("ball", Mball, 2, 0.0, 0.75, 1.0)]
        for b in sc.blades:
            piv = b["P"] + b["U"] * 1.38
            z = b["T"] / np.linalg.norm(b["T"])
            x = np.cross(np.array([0, 1.0, 0]), z)
            x /= np.linalg.norm(x)
            Rb = np.stack([x, np.array([0, 1.0, 0]), z], axis=1) @ rodrigues(np.array([0, 0, 1.0]), sc.blade_angle(b, s))
            M = np.eye(4, dtype=np.float32)
            M[:3, :3], M[:3, 3] = Rb, piv
            objs += [("blade", M, 0, 0.6, 0.95, 1.0), ("blade_edge", M, 0, 0.0, 0.9, 1.0)]
        for lf in sc.lifts:
            r = sc.c["rails"][lf["rail"]]
            base = lf["s_c"] - T3.BALL_R - 0.05 + C.V_LIFT * (s - lf["t_c"])
            for kk in range(-12, 13):
                sv = base + kk * 0.9
                if lf["s_lo"] + 0.1 < sv < lf["s_hi"] - 0.1:
                    p, t, u = rail_point(r, sv)
                    M = np.eye(4, dtype=np.float32)
                    rr = np.cross(t, u)
                    M[:3, :3] = np.stack([rr, u, t], axis=1)
                    M[:3, 3] = p - u * (T3.BALL_R - 0.05)
                    objs.append(("pusher", M, 0, 0.3, 0.6, 1.0))
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        for name, M, *_ in objs:
            if name in ("floor", "neon", "rim", "blade_edge"):
                continue
            self._set(self.sprog, u_light=self.light, u_model=np.asarray(M, np.float32))
            self.meshes[name][1].render()
        self.msfbo.use()
        self.msfbo.clear(0, 0, 0, 1, depth=1.0)
        ctx.disable(moderngl.DEPTH_TEST)
        self.quads["sky"].render(moderngl.TRIANGLE_STRIP)
        ctx.enable(moderngl.DEPTH_TEST)
        if kind == "side":
            proj = ortho(-h * ASPECT, h * ASPECT, -h, h, 8.0 - 0.55, 60.0)
            view = look_at(eye, tgt)
        elif kind == "top":
            proj = ortho(-h * ASPECT, h * ASPECT, -h, h, 6.0 - 0.45, 40.0)
            view = look_at(eye, tgt, (0, 0, -1))
        else:
            proj = perspective(FOVY, ASPECT, 0.05, 160)
            view = look_at(eye, tgt)
        vp = proj @ view
        self.shadow_tex.use(0)
        glow = 0.55 + 0.25 * math.sin(t_video * 5)
        if fx and t_video >= self.v_cup:
            glow = 1.0 + 1.2 * math.exp(-(t_video - self.v_cup) * 2.0)
        self._set(self.prog, u_vp=vp, u_light=self.light, u_eye=np.array(eye, np.float32), u_sun=self.sun.astype(np.float32),
                  u_shadow=0, u_ballrot=brot.T.astype(np.float32), u_fog=np.array(TH["fog"], np.float32),
                  u_time=t_video, u_cupglow=glow)
        for name, M, mode, metal, gloss, eg in objs:
            self._set(self.prog, u_model=np.asarray(M, np.float32), u_mode=mode, u_metal=metal, u_gloss=gloss,
                      u_emit_gain=eg, u_reflect=0.35 if name == "ball" else 1.0)
            self.meshes[name][0].render()
        if fx and t_video >= self.v_cup:
            data = R3.Renderer._spark_data(self, t_video - self.v_cup)
            if data is not None:
                self.pts_buf.write(data.tobytes())
                ctx.enable(moderngl.BLEND)
                ctx.blend_func = moderngl.ONE, moderngl.ONE
                ctx.depth_mask = False
                self._set(self.pprog, u_vp=vp, u_scale=1.0 if kind not in ("side", "top") else 6.0)
                self.pts_vao.render(moderngl.POINTS, vertices=len(data))
                ctx.depth_mask = True
                ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(self.hdr_fbo, self.msfbo)

    # post() from the probe uses these names
    @property
    def bright(self):
        return self.qp["bright"]

    @property
    def blur(self):
        return self.qp["blur"]

    @property
    def final(self):
        return self.qp["final"]

    def frame(self, k):
        eyes, tgts, hs, kinds = self.cams
        n_act = self.n_act
        t_video = k / FPS
        if k < n_act:
            self.render_hdr(self.smap[k], eyes[k], tgts[k], hs[k], kinds[k], t_video)
            img = self.post(k)
            return np.ascontiguousarray(img[..., [2, 1, 0, 3]]).tobytes()
        # whip pan back to the first frame (perspective shots at both ends), world resets under the blur
        e0, g0 = eyes[n_act - 1], tgts[n_act - 1]
        e1, g1 = eyes[0], tgts[0]
        sub = 5
        acc = np.zeros((H, W, 4), np.float32)
        for j in range(sub):
            u = (k - n_act + (j + 0.5) / sub) / WHIP
            e = ease(u)
            lift = np.array([0, 3.5, 0]) * math.sin(math.pi * e)
            eye = e0 + (e1 - e0) * e + lift
            tgt = g0 + (g1 - g0) * e + lift
            if u < 0.5:
                self.render_hdr(self.smap[n_act - 1] + (k - n_act) / FPS, eye, tgt, 0, "persp", t_video)
            else:
                self.render_hdr(0.0, eye, tgt, 0, "persp", 0.0, fx=False)
            acc += self.post(k * 7 + j)
        img = np.clip(acc / sub + 0.5, 0, 255).astype(np.uint8)
        return np.ascontiguousarray(img[..., [2, 1, 0, 3]]).tobytes()


# ----------------------------------------------------------------------------- quiet sound
def build_audio(fm: Film):
    sc = fm.sc
    dur = fm.n_frames / FPS
    mx = Mixer(seconds=dur + 2.0)
    rng = np.random.default_rng(21)
    vt = np.arange(fm.n_act) / FPS
    s_end = fm.smap[-1]

    def v_of(s):
        return float(np.interp(s, fm.smap, vt))
    # soft rolling bed
    amp = np.zeros(fm.n_act)
    hz = np.zeros(fm.n_act)
    for f in range(fm.n_act):
        k = int(np.clip(np.searchsorted(sc.rt, fm.smap[f]), 0, len(sc.rt) - 1))
        v = np.linalg.norm(sc.rv[k])
        on = sc.ron[k] or (sc.rt[k] > sc.t_rim and abs(sc.rv[k][1]) < 0.05 and v > 0.05)
        amp[f] = 0.05 * min(1.2, v / 4.0) ** 0.9 if on else 0.0
        hz[f] = 45 + 12 * v
    ts = np.arange(len(mx.buf)) / SR
    env = np.interp(ts, vt, amp, right=0)
    fq = np.interp(ts, vt, hz, right=45)
    nz = rng.standard_normal(len(mx.buf))
    band = np.convolve(nz, np.ones(24) / 24, "same") - np.convolve(nz, np.ones(200) / 200, "same")
    mx.buf += (band * 3.0 + np.sin(2 * np.pi * np.cumsum(fq) / SR) * 0.3) * env
    # lift: soft ratchet clicks while carried
    for lf in sc.lifts:
        r = sc.c["rails"][lf["rail"]]
        t = lf["t_c"]
        t_end = lf["t_c"] + (lf["s_hi"] - lf["s_c"]) / C.V_LIFT
        while t < min(t_end, s_end):
            mx.put(tick(rng.uniform(900, 1100), rng, bright=0.3), v_of(t), 0.035)
            t += 0.3 / C.V_LIFT
    # blades: soft air swish only for the near misses
    for b in sc.blades:
        if b["phase"] <= s_end:
            mx.put(whoosh(0.45, 300, 2500, rng), v_of(b["phase"]) - 0.22, 0.12)
    # loops + jumps: gentle air, landings a soft thock
    for name in ("enter_loop", "enter_loop2"):
        t = sc.first(name)
        mx.put(whoosh(1.2, 200, 1800, rng), v_of(t), 0.08)
    for t in sc.launch:
        mx.put(whoosh(0.6, 250, 2200, rng), v_of(t) - 0.15, 0.08)
    for t in sc.land:
        mx.put(thunk(120, 0.3, rng), v_of(t), 0.08)
        mx.put(tick(1800, rng, bright=0.25), v_of(t), 0.03)
    # cup: soft wooden knocks + one quiet chime
    first = True
    for (t, kind, mag) in sc.ev:
        if kind.startswith("cup") and t <= s_end:
            g = min(1.0, float(mag) / 4.0)
            mx.put(thunk(150, 0.3, rng), v_of(t), 0.06 + 0.06 * g)
            if first:
                first = False
                mx.put(glass_tick(major_hz(7, 72), rng), v_of(t) + 0.05, 0.05)
                mx.put(glass_tick(major_hz(11, 72), rng), v_of(t) + 0.2, 0.04)
    mx.put(whoosh(WHIP / FPS + 0.2, 400, 4000, rng), (fm.n_act - 4) / FPS, 0.07)
    mx.peak = 0.42
    return mx


def encode(fm: Film, mixer: Mixer, out_path):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dur = fm.n_frames / FPS
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        wav = os.path.join(tmp, "a.wav")
        # loop-safe: the tail after the end folds onto the start
        mixer.write(wav, length=dur, wrap=True, peak=mixer.peak)
        tmpv = os.path.join(tmp, "v.mp4")
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
               "-profile:v", "high", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "160k", "-t", f"{dur:.3f}", tmpv]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(fm.n_frames):
            p.stdin.write(fm.frame(i))
        p.stdin.close()
        err = p.stderr.read().decode(errors="replace")
        if p.wait() != 0:
            raise RuntimeError(err)
        os.replace(tmpv, out_path)
    return out_path
