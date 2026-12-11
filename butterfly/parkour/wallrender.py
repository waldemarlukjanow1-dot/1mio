"""Format 5 renderer - "Jingle Wall": a cosy Christmas wall in low winter sun, snow-capped xylophone bars
coloured by pitch, a glass marble, one continuous camera that looks down along the wall and follows the ball.

Visual language taken from the reference (analysis in docs/WALLRUN_SYSTEM.md):
  * camera in front of the wall, above the ball, looking down along it (~30 deg) with a slight roll
  * warm cream wall, low sun through a window -> big light patches with mullion shadows, long shadows
  * colourful bars with a snow cap and wavy snow drip on the front face, snow puffs when hit
  * Christmas decoration in the free space (pictures, wreaths, stockings, shelves, window, fairy lights)
  * falling snow in front of the wall, no text, no cuts
"""
from __future__ import annotations

import math
import os
import subprocess
import tempfile
from pathlib import Path

import moderngl
import numpy as np

from butterfly.parkour import wallrun as WR
from butterfly.parkour.render3d import (FS_BLUR, FS_BRIGHT, FS_FINAL, VS_QUAD, VS_SHADOW, FS_SHADOW, MeshData,
                                        _vert, cylinder, look_at, ortho, perspective)
from butterfly.satisfy.common import FPS, H, SR, W, Mixer, bell, mallet, thunk, whoosh

Z_BALL = 0.18         # ball centre in front of the wall (bars are 0.36 deep)
SHADOW_RES = 2048
WHIP = 26             # frames of the loop whip (end -> start)

PITCH_COL = {0: (0.86, 0.22, 0.24), 2: (0.96, 0.55, 0.18), 4: (0.97, 0.80, 0.20), 5: (0.40, 0.76, 0.26),
             7: (0.18, 0.70, 0.80), 9: (0.24, 0.40, 0.86), 11: (0.62, 0.40, 0.86)}
PITCH_COL.update({1: PITCH_COL[0], 3: PITCH_COL[2], 6: PITCH_COL[5], 8: PITCH_COL[7], 10: PITCH_COL[9]})

# ----------------------------------------------------------------------------- shaders
VS = """
#version 330
uniform mat4 u_vp; uniform mat4 u_model; uniform mat4 u_light;
in vec3 in_pos; in vec3 in_norm; in vec3 in_col; in float in_emit;
out vec3 v_pos; out vec3 v_norm; out vec3 v_col; out float v_emit; out vec4 v_ls; out vec3 v_obj; out vec3 v_onorm;
void main(){
  vec4 wp = u_model * vec4(in_pos, 1.0);
  v_pos = wp.xyz; v_norm = mat3(u_model) * in_norm; v_col = in_col; v_emit = in_emit;
  v_obj = in_pos; v_onorm = in_norm;
  v_ls = u_light * wp;
  gl_Position = u_vp * wp;
}"""

FS = """
#version 330
uniform vec3 u_eye; uniform vec3 u_L; uniform vec3 u_suncol; uniform sampler2DShadow u_shadow;
uniform int u_mode; uniform float u_gloss; uniform mat3 u_ballrot; uniform float u_th; uniform float u_seed;
uniform vec3 u_barcol; uniform float u_texel;
in vec3 v_pos; in vec3 v_norm; in vec3 v_col; in float v_emit; in vec4 v_ls; in vec3 v_obj; in vec3 v_onorm;
out vec4 f_col;

float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y);
}
float shadow(){
  vec3 p = v_ls.xyz / v_ls.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
  float s = 0.0;
  for (int i=-2;i<=2;i++) for (int j=-2;j<=2;j++)
    s += texture(u_shadow, vec3(p.xy + vec2(i,j) * u_texel * 0.9, p.z - 0.0009));
  return s / 25.0;
}
// sunlight comes through a big window that is off-screen: projected panes + mullions on everything
float gobo(vec3 p){
  vec2 q = p.xy + u_L.xy / u_L.z * (4.0 - p.z);
  vec2 wq = q / vec2(6.5, 9.0) + vec2(0.13, 0.31);
  vec2 wf = abs(fract(wq) - 0.5);
  float soft = 0.03;
  float inwin = (1.0 - smoothstep(0.17 - soft, 0.17 + soft, wf.x)) * (1.0 - smoothstep(0.24 - soft, 0.24 + soft, wf.y));
  vec2 cell = (q + vec2(0.3, 0.2)) / vec2(1.1, 1.5);
  vec2 f = abs(fract(cell) - 0.5);
  float mull = smoothstep(0.44, 0.475, max(f.x, f.y));
  float blind = 0.5 + 0.5 * smoothstep(-0.2, 0.2, sin((q.x * 0.7 + q.y) * 1.3));
  return mix(0.22, 1.0, inwin * (1.0 - mull * 0.85)) * mix(0.75, 1.0, blind);
}
vec3 env(vec3 r){
  vec3 c = mix(vec3(0.55,0.42,0.33), vec3(0.98,0.90,0.80), smoothstep(-0.4, 0.8, r.y));
  c += vec3(1.6,1.35,1.0) * smoothstep(0.86, 0.97, dot(r, normalize(vec3(-0.45,0.55,0.70))));
  return c;
}
vec3 painting(vec2 uv, float seed){
  vec3 sky = mix(vec3(0.10,0.14,0.30), vec3(0.32,0.30,0.52), uv.y);
  float hill = 0.32 + 0.06 * sin(uv.x * 6.0 + seed * 3.0) + 0.03 * sin(uv.x * 15.0 + seed);
  vec3 c = uv.y > hill ? sky : vec3(0.88,0.90,0.96) * (0.85 + 0.15 * uv.y / hill);
  float star = step(0.985, hash(floor(uv * vec2(60.0, 80.0)) + seed)) * step(hill + 0.15, uv.y);
  c += star * 0.8;
  // little house with warm windows
  vec2 h = (uv - vec2(0.35 + 0.3 * fract(seed * 7.1), hill + 0.02)) / vec2(0.26, 0.2);
  if (h.x > 0.0 && h.x < 1.0 && h.y > 0.0 && h.y < 1.0) {
    c = vec3(0.45,0.20,0.14);
    if (fract(h.x * 3.0) > 0.35 && fract(h.x * 3.0) < 0.75 && h.y > 0.3 && h.y < 0.7) c = vec3(1.5,1.0,0.45);
  }
  if (h.x > -0.12 && h.x < 1.12 && h.y >= 1.0 && h.y < 1.0 + 0.6 * (0.62 - abs(h.x - 0.5))) c = vec3(0.92,0.94,1.0);
  // fir trees
  for (int k = 0; k < 3; k++) {
    float tx = fract(seed * (1.7 + float(k)) + 0.27 * float(k)) * 0.9 + 0.05;
    vec2 t = uv - vec2(tx, hill - 0.02);
    if (t.y > 0.0 && t.y < 0.32 && abs(t.x) < (0.32 - t.y) * 0.32) c = vec3(0.08,0.22,0.14) + 0.4 * step(0.8, fract(t.y * 14.0));
  }
  return c;
}
vec3 outside(vec2 uv){
  vec3 sky = mix(vec3(0.75,0.85,0.98), vec3(0.45,0.62,0.90), uv.y);
  float g = 0.28 + 0.03 * sin(uv.x * 9.0);
  vec3 c = uv.y > g ? sky : vec3(0.95,0.97,1.0);
  for (int k = 0; k < 4; k++) {
    float tx = 0.12 + 0.26 * float(k) + 0.05 * sin(float(k) * 3.7);
    vec2 t = uv - vec2(tx, g - 0.03);
    float hgt = 0.42 + 0.12 * fract(float(k) * 0.37);
    if (t.y > 0.0 && t.y < hgt && abs(t.x) < (hgt - t.y) * 0.28) c = mix(vec3(0.20,0.36,0.30), vec3(0.95), step(0.75, fract(t.y * 11.0 + t.x * 4.0)));
  }
  return c * 1.6;
}
void main(){
  vec3 N = normalize(v_norm);          // analytic normals everywhere (winding is not relied on)
  vec3 V = normalize(u_eye - v_pos);
  vec3 L = normalize(u_L);
  vec3 base = v_col; float gloss = u_gloss; vec3 emit = v_col * v_emit;
  float sh = shadow();
  float gb = gobo(v_pos);
  float sun = sh * gb;
  vec3 col;
  float ndl = max(dot(N, L), 0.0);
  vec3 amb = mix(vec3(0.24,0.20,0.18), vec3(0.42,0.37,0.33), N.y * 0.5 + 0.5) * 0.78;
  if (u_mode == 1) {                                   // wall plaster
    float n = noise(v_pos.xy * 7.0) * 0.6 + noise(v_pos.xy * 23.0) * 0.4;
    base = vec3(0.86, 0.75, 0.63) * (0.95 + 0.07 * n);
    col = base * (u_suncol * ndl * sun + amb);
  } else if (u_mode == 2) {                            // glass marble with an orange swirl core
    vec3 o = u_ballrot * normalize(v_obj);
    float th = atan(o.y, o.x) + 2.2 * o.z;
    float rib = smoothstep(0.25, 0.95, sin(th * 2.0) * 0.5 + 0.5) * (1.0 - smoothstep(0.55, 0.98, abs(o.z)));
    vec3 core = mix(vec3(0.62,0.12,0.03), vec3(0.95,0.36,0.08), rib);
    float nv = max(dot(N, V), 0.0);
    float fres = 0.04 + 0.96 * pow(1.0 - nv, 5.0);
    vec3 trans = core * (0.45 + 0.55 * nv) * (0.55 + 0.6 * ndl * sun) + vec3(1.0,0.55,0.2) * 0.35 * max(dot(-N, L), 0.0);
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(N, H), 0.0), 220.0) * 2.4 * sun;
    vec3 R = reflect(-V, N);
    col = trans * (1.0 - fres * 0.7) + env(R) * fres * 0.38 + u_suncol * spec;
  } else if (u_mode == 4) {                            // snow-capped bar
    vec3 on = normalize(v_onorm);
    float drip = 0.024 + 0.016 * sin(v_obj.x * 21.0 + u_seed) + 0.010 * sin(v_obj.x * 53.0 + u_seed * 2.0)
               + 0.012 * smoothstep(0.55, 0.6, v_obj.z);
    bool snow = on.y > 0.5 || (v_obj.y > u_th * 0.5 - drip && on.y > -0.5);
    vec3 paint = u_barcol * u_barcol * 1.15 * (0.92 + 0.08 * noise(v_obj.xz * 30.0));
    base = snow ? vec3(0.96, 0.97, 1.0) * (0.93 + 0.07 * noise(v_obj.xz * 55.0)) : paint;
    gloss = snow ? 0.1 : 0.45;
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(N, H), 0.0), snow ? 30.0 : 90.0) * (snow ? 0.12 : 0.35) * sun;
    col = base * (u_suncol * ndl * sun + amb) + u_suncol * spec;
    if (snow) col += vec3(0.9) * step(0.995, hash(floor(v_obj.xz * 140.0))) * sun * 0.8;
  } else if (u_mode == 5) {                            // painting canvas
    base = painting(v_col.xy, v_col.z);
    col = base * (u_suncol * ndl * sun * 0.8 + amb);
  } else if (u_mode == 6) {                            // window: bright snowy outside
    col = outside(v_col.xy);
  } else if (u_mode == 7) {                            // snow lumps
    col = vec3(0.96,0.97,1.0) * (u_suncol * ndl * sun + amb) + vec3(0.6) * step(0.993, hash(floor(v_pos.xy * 160.0)));
  } else {
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(N, H), 0.0), mix(8.0, 160.0, gloss)) * gloss * sun;
    col = base * (u_suncol * ndl * sun + amb) + u_suncol * spec * 0.6;
  }
  col += emit;
  f_col = vec4(col, 1.0);
}"""

VS_PTS = """
#version 330
uniform mat4 u_vp; uniform float u_scale;
in vec3 in_pos; in float in_size; in float in_alpha;
out float v_a;
void main(){ vec4 p = u_vp * vec4(in_pos, 1.0); gl_Position = p; gl_PointSize = max(1.5, u_scale * in_size / p.w); v_a = in_alpha; }"""
FS_PTS = """
#version 330
in float v_a; out vec4 f_col;
void main(){ vec2 d = gl_PointCoord - 0.5; float a = smoothstep(0.5, 0.15, length(d)) * v_a;
  f_col = vec4(vec3(1.0, 0.99, 0.97) * 1.15, a); }"""

FS_FINAL_W = FS_FINAL.replace("c *= 1.0 - 0.45 * smoothstep(0.35, 0.85, length(d * vec2(1.0, 0.75)));",
                              "c *= 1.0 - 0.22 * smoothstep(0.45, 0.95, length(d * vec2(1.0, 0.75)));")
assert FS_FINAL_W != FS_FINAL
FS_FINAL_W = FS_FINAL_W.replace("texture(u_bloom, uv).rgb * 0.55 + texture(u_bloom2, uv).rgb * 0.45",
                                "texture(u_bloom, uv).rgb * 0.28 + texture(u_bloom2, uv).rgb * 0.22")


# ----------------------------------------------------------------------------- geometry helpers
def box(md, c, X, Y, Z, hx, hy, hz, col, emit=0.0):
    c, X, Y, Z = (np.asarray(v, float) for v in (c, X, Y, Z))
    for ax, a1, a2, h, h1, h2 in ((X, Y, Z, hx, hy, hz), (Y, Z, X, hy, hz, hx), (Z, X, Y, hz, hx, hy)):
        for s in (-1, 1):
            n = ax * s
            fc = c + n * h
            pts = [fc + a1 * h1 * u + a2 * h2 * v for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            vs = [_vert(p, n, col, emit) for p in pts]
            md.add(vs, [0, 1, 2, 0, 2, 3])


def blob(md, c, rad, col, nu=12, nv=8, emit=0.0):
    rad = np.asarray(rad, float)
    verts, idx = [], []
    for i in range(nv + 1):
        th = math.pi * i / nv
        for j in range(nu + 1):
            ph = 2 * math.pi * j / nu
            n = np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)])
            nn = n / rad
            verts.append(_vert(np.asarray(c) + n * rad, nn / np.linalg.norm(nn), col, emit))
    for i in range(nv):
        for j in range(nu):
            a, b = i * (nu + 1) + j, i * (nu + 1) + j + 1
            idx += [a, a + nu + 1, b, b, a + nu + 1, b + nu + 1]
    md.add(verts, idx)


def torus(md, c, R, r, col_fn, nu=48, nv=12, emit=0.0):
    """torus lying in the wall plane (axis +z)."""
    verts, idx = [], []
    for i in range(nu + 1):
        a = 2 * math.pi * i / nu
        ca, sa = math.cos(a), math.sin(a)
        for j in range(nv + 1):
            b = 2 * math.pi * j / nv
            n = np.array([ca * math.cos(b), sa * math.cos(b), math.sin(b)])
            p = np.asarray(c) + np.array([ca * R, sa * R, 0]) + n * r
            verts.append(_vert(p, n, col_fn(a, b), emit))
    for i in range(nu):
        for j in range(nv):
            a0, b0 = i * (nv + 1) + j, i * (nv + 1) + j + 1
            idx += [a0, a0 + nv + 1, b0, b0, a0 + nv + 1, b0 + nv + 1]
    md.add(verts, idx)


def quad(md, c, X, Y, hx, hy, n, uvcol=None, col=(1, 1, 1), emit=0.0):
    c, X, Y = (np.asarray(v, float) for v in (c, X, Y))
    vs = []
    for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
        p = c + X * hx * (2 * u - 1) + Y * hy * (2 * v - 1)
        cc = (u, v, uvcol) if uvcol is not None else col
        vs.append(_vert(p, n, cc, emit))
    md.add(vs, [0, 1, 2, 0, 2, 3])


EX, EY, EZ = np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])
WOOD = (0.47, 0.28, 0.15)
WOOD_D = (0.33, 0.19, 0.10)
GOLD = (0.88, 0.66, 0.28)
RED = (0.72, 0.10, 0.12)
GREEN = (0.12, 0.36, 0.18)
CREAM = (0.95, 0.92, 0.86)


# ----------------------------------------------------------------------------- decoration
class Decor:
    """Places Christmas decoration on the free wall space (never where the ball flies or a bar sits)."""

    def __init__(self, run: WR.Run, seed=5):
        self.rng = np.random.default_rng(seed)
        ts = np.arange(run.t_first - 0.3, run.box_end, 1 / 60)
        self.path = np.array([run.state(t)[0] for t in ts])
        self.bars = run.bars
        self.md = {"def": MeshData(), "paint": MeshData(), "window": MeshData(), "snow": MeshData()}
        self.foot = []          # (x, y, r)
        self.lights = []        # emissive bulbs (for the bloom)
        ys = self.path[:, 1]
        self.y0, self.y1 = ys.min() - 3.0, ys.max() + 3.0

    def bar_dist(self, pts):
        C, T, N, HL, TH, _ = WR.Planner.bar_arrays(None, self.bars)
        return WR.obb_dist(np.atleast_2d(pts), C, T, N, HL, TH).min(axis=1)

    def free(self, x, y, r, protrude):
        p = np.array([[x, y]])
        if self.foot:
            F = np.array(self.foot)
            if np.any(np.hypot(F[:, 0] - x, F[:, 1] - y) < F[:, 2] + r + 0.06):
                return False
        if self.bar_dist(p)[0] < r + 0.08:
            return False
        if protrude:
            if np.min(np.hypot(self.path[:, 0] - x, self.path[:, 1] - y)) < r + 0.24:
                return False
        return True

    def build(self):
        rng = self.rng
        kinds = ["frame", "frame", "wreath", "stocking", "shelf", "bells", "frame", "wreath", "stocking", "shelf"]
        y = self.y1
        k = 0
        win_next = self.y1 - 2.0
        while y > self.y0:
            if y < win_next:
                for _ in range(30):
                    x = rng.uniform(-2.2, 2.2)
                    if self.free(x, y, 0.95, False) and self.window(x, y):
                        win_next = y - rng.uniform(7.0, 10.0)
                        break
            for _ in range(5):
                kind = kinds[k % len(kinds)]
                x = rng.uniform(-2.8, 2.8)
                yy = y + rng.uniform(-0.4, 0.4)
                if getattr(self, kind)(x, yy):
                    k += 1
            if rng.uniform() < 0.35:
                self.garland(y + rng.uniform(-0.3, 0.3))
            y -= 0.9
        return self.md

    # ---- items ------------------------------------------------------------------
    def frame(self, x, y):
        w, h = self.rng.uniform(0.38, 0.62), self.rng.uniform(0.34, 0.56)
        r = math.hypot(w, h) / 2
        if not self.free(x, y, r, False):
            return False
        self.foot.append((x, y, r))
        md = self.md["def"]
        fw = 0.045
        fc = GOLD if self.rng.uniform() < 0.4 else WOOD
        for (cx, cy, hx, hy) in ((x, y + h / 2, w / 2 + fw, fw / 2), (x, y - h / 2, w / 2 + fw, fw / 2),
                                 (x - w / 2, y, fw / 2, h / 2), (x + w / 2, y, fw / 2, h / 2)):
            box(md, (cx, cy, 0.03), EX, EY, EZ, hx, hy, 0.03, fc)
        quad(self.md["paint"], (x, y, 0.025), EX, EY, w / 2, h / 2, EZ, uvcol=float(self.rng.uniform(0, 9)))
        return True

    def window(self, x, y):
        w, h = 1.05, 1.45
        md = self.md["def"]
        self.foot.append((x, y, 0.92))
        fw = 0.06
        for (cx, cy, hx, hy) in ((x, y + h / 2, w / 2 + fw, fw), (x, y - h / 2, w / 2 + fw, fw),
                                 (x - w / 2, y, fw, h / 2), (x + w / 2, y, fw, h / 2),
                                 (x, y, w / 2, 0.018), (x, y + h / 4, w / 2, 0.015), (x, y - h / 4, w / 2, 0.015),
                                 (x, y, 0.018, h / 2)):
            box(md, (cx, cy, 0.05), EX, EY, EZ, hx, hy, 0.05, CREAM)
        box(md, (x, y - h / 2 - 0.07, 0.11), EX, EY, EZ, w / 2 + 0.12, 0.035, 0.11, CREAM)   # sill
        for k in range(9):
            blob(self.md["snow"], (x - w / 2 + w * (k + 0.5) / 9, y - h / 2 - 0.03, 0.1 + 0.04 * math.sin(k)),
                 (0.08, 0.03, 0.07), (1, 1, 1))
        quad(self.md["window"], (x, y, 0.01), EX, EY, w / 2, h / 2, EZ, uvcol=0.0)
        return True

    def wreath(self, x, y):
        R = self.rng.uniform(0.2, 0.27)
        if not self.free(x, y, R + 0.1, False):
            return False
        self.foot.append((x, y, R + 0.1))
        rng = self.rng
        md = self.md["def"]
        jit = rng.uniform(0, 1, 64)
        torus(md, (x, y, 0.07), R, 0.065,
              lambda a, b: tuple(np.array(GREEN) * (0.75 + 0.5 * jit[int(a / (2 * math.pi) * 63)])), nu=40, nv=10)
        for _ in range(26):
            a = rng.uniform(0, 2 * math.pi)
            rr = R + rng.normal(0, 0.03)
            blob(md, (x + rr * math.cos(a), y + rr * math.sin(a), 0.1 + rng.uniform(0, 0.04)),
                 (0.05, 0.05, 0.03), tuple(np.array(GREEN) * rng.uniform(0.7, 1.25)), nu=6, nv=4)
        for _ in range(9):
            a = rng.uniform(0, 2 * math.pi)
            blob(md, (x + R * math.cos(a), y + R * math.sin(a), 0.14), (0.022, 0.022, 0.022), RED, nu=8, nv=6)
        by = y - R
        blob(md, (x - 0.07, by, 0.14), (0.08, 0.045, 0.03), RED)
        blob(md, (x + 0.07, by, 0.14), (0.08, 0.045, 0.03), RED)
        blob(md, (x, by, 0.15), (0.03, 0.03, 0.03), RED)
        box(md, (x - 0.04, by - 0.12, 0.13), (0.94, -0.34, 0), (0.34, 0.94, 0), EZ, 0.018, 0.1, 0.008, RED)
        box(md, (x + 0.04, by - 0.12, 0.13), (0.94, 0.34, 0), (-0.34, 0.94, 0), EZ, 0.018, 0.1, 0.008, RED)
        return True

    def stocking(self, x, y):
        if not self.free(x, y, 0.32, False):
            return False
        self.foot.append((x, y, 0.32))
        md = self.md["def"]
        col = RED if self.rng.uniform() < 0.6 else (0.15, 0.42, 0.24)
        box(md, (x, y + 0.02, 0.06), EX, EY, EZ, 0.09, 0.17, 0.05, col)
        box(md, (x + 0.08, y - 0.14, 0.06), EX, EY, EZ, 0.15, 0.07, 0.05, col)
        blob(md, (x + 0.22, y - 0.14, 0.06), (0.06, 0.07, 0.05), col)
        box(self.md["snow"], (x, y + 0.2, 0.07), EX, EY, EZ, 0.115, 0.05, 0.065, (1, 1, 1))
        cylinder(md, (x, y + 0.27, 0.0), (x, y + 0.27, 0.06), 0.012, GOLD, n=8)
        return True

    def bells(self, x, y):
        if not self.free(x, y, 0.22, False):
            return False
        self.foot.append((x, y, 0.22))
        md = self.md["def"]
        for dx in (-0.07, 0.07):
            blob(md, (x + dx, y - 0.05, 0.09), (0.075, 0.09, 0.075), GOLD)
            blob(md, (x + dx, y - 0.14, 0.09), (0.02, 0.02, 0.02), (0.5, 0.35, 0.12))
        blob(md, (x - 0.06, y + 0.1, 0.11), (0.07, 0.04, 0.03), RED)
        blob(md, (x + 0.06, y + 0.1, 0.11), (0.07, 0.04, 0.03), RED)
        return True

    def shelf(self, x, y):
        w = self.rng.uniform(0.7, 1.0)
        if not self.free(x, y + 0.15, w / 2 + 0.05, True):
            return False
        self.foot.append((x, y + 0.15, w / 2 + 0.05))
        rng = self.rng
        md = self.md["def"]
        box(md, (x, y, 0.2), EX, EY, EZ, w / 2, 0.022, 0.2, WOOD)
        for dx in (-w / 2 + 0.1, w / 2 - 0.1):
            box(md, (x + dx, y - 0.07, 0.1), EX, EY, EZ, 0.018, 0.05, 0.1, WOOD_D)
        for k in range(7):
            blob(self.md["snow"], (x - w / 2 + w * (k + 0.5) / 7, y + 0.025, 0.3 + 0.08 * math.sin(k * 2.3)),
                 (0.07, 0.018, 0.06), (1, 1, 1), nu=8, nv=5)
        cx = x - w / 2 + 0.12
        while cx < x + w / 2 - 0.1:
            item = rng.choice(["gift", "candle", "tree", "globe"])
            if item == "gift":
                s = rng.uniform(0.06, 0.1)
                col = [RED, (0.20, 0.45, 0.30), (0.25, 0.35, 0.70), GOLD][rng.integers(4)]
                box(md, (cx, y + 0.022 + s, 0.22), EX, EY, EZ, s, s, s, col)
                box(md, (cx, y + 0.022 + s, 0.22), EX, EY, EZ, 0.012, s + 0.002, s + 0.002, CREAM)
                cx += 2 * s + 0.07
            elif item == "candle":
                cylinder(md, (cx, y + 0.022, 0.22), (cx, y + 0.2, 0.22), 0.025, CREAM, n=12)
                blob(md, (cx, y + 0.225, 0.22), (0.012, 0.025, 0.012), (1.0, 0.7, 0.3), emit=6.0)
                self.lights.append((cx, y + 0.225))
                cx += 0.12
            elif item == "tree":
                for k, (hh, rr) in enumerate(((0.0, 0.11), (0.08, 0.085), (0.15, 0.06))):
                    blob(md, (cx, y + 0.07 + hh, 0.22), (rr, 0.07, rr), GREEN, nu=10, nv=6)
                blob(md, (cx, y + 0.29, 0.22), (0.02, 0.02, 0.02), GOLD, emit=1.5)
                cx += 0.25
            else:
                blob(md, (cx, y + 0.11, 0.22), (0.075, 0.075, 0.075), (0.75, 0.85, 0.95))
                box(md, (cx, y + 0.04, 0.22), EX, EY, EZ, 0.06, 0.02, 0.06, WOOD_D)
                cx += 0.2
        return True

    def garland(self, y):
        x0, x1 = -2.6, 2.6
        xs = np.linspace(x0, x1, 120)
        sag = 0.25
        ys = y - sag * (1 - ((xs - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2)
        pts = np.column_stack([xs, ys])
        if np.min(self.bar_dist(pts)) < 0.1:
            return False
        if self.foot:
            F = np.array(self.foot)
            d = np.hypot(pts[:, None, 0] - F[None, :, 0], pts[:, None, 1] - F[None, :, 1]) - F[None, :, 2]
            if np.min(d) < 0.08:
                return False
        md = self.md["def"]
        for k in range(len(xs) - 1):
            cylinder(md, (xs[k], ys[k], 0.03), (xs[k + 1], ys[k + 1], 0.03), 0.006, (0.08, 0.2, 0.1), n=5)
        cols = [(1.0, 0.75, 0.35), (1.0, 0.45, 0.35), (0.6, 1.0, 0.6), (0.6, 0.75, 1.0)]
        for k, xb in enumerate(np.arange(x0 + 0.1, x1, 0.22)):
            yb = np.interp(xb, xs, ys) - 0.03
            blob(md, (xb, yb, 0.04), (0.018, 0.028, 0.018), cols[k % 4], nu=8, nv=6, emit=4.0)
        for xx, yy in zip(xs[::12], ys[::12]):
            self.foot.append((xx, yy, 0.05))
        return True


# ----------------------------------------------------------------------------- the film
class WallFilm:
    def __init__(self, run: WR.Run, cfg: dict):
        self.run, self.cfg = run, cfg
        cam = cfg.get("camera", {})
        self.fovy = cam.get("fovy", 40.0)
        self.dist = cam.get("dist", 6.2)
        self.pitch = math.radians(cam.get("pitch", 31.0))
        self.yaw = math.radians(cam.get("yaw", -13.0))
        self.roll = math.radians(cam.get("roll", 7.0))
        self.n_frames = int(round(run.loop_len * FPS))
        self.T = self.n_frames / FPS
        run.box_end = self.T
        self.L = np.array(cfg.get("sun_dir", [-0.52, 0.56, 0.64]), float)
        self.L /= np.linalg.norm(self.L)
        self.suncol = np.array([1.0, 0.84, 0.64]) * 1.75
        self.hits = run.hits()
        self.bar_hits = {}
        for t, m, kind, j in self.hits:
            self.bar_hits.setdefault(j, []).append(t)
        self._gl()
        self._meshes()
        self._camera()
        self._snow()

    # ------------------------------------------------------------------ GL setup
    def _gl(self):
        ctx = self.ctx = moderngl.create_standalone_context(backend="egl")
        ctx.enable(moderngl.DEPTH_TEST | moderngl.PROGRAM_POINT_SIZE)
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.sprog = ctx.program(vertex_shader=VS_SHADOW, fragment_shader=FS_SHADOW)
        self.pprog = ctx.program(vertex_shader=VS_PTS, fragment_shader=FS_PTS)
        self.bright = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BRIGHT)
        self.blur = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BLUR)
        self.final = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_FINAL_W)
        q = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32).tobytes())
        self.quads = {k: ctx.vertex_array(p, [(q, "2f", "in_pos")]) for k, p in
                      (("bright", self.bright), ("blur", self.blur), ("final", self.final))}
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
        self.out_tex = ctx.texture((W, H), 4)
        self.out_fbo = ctx.framebuffer(color_attachments=[self.out_tex])
        self.shadow_tex = ctx.depth_texture((SHADOW_RES, SHADOW_RES))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.pts_buf = ctx.buffer(reserve=4 * 5 * 6000)
        self.pts_vao = ctx.vertex_array(self.pprog, [(self.pts_buf, "3f 1f 1f", "in_pos", "in_size", "in_alpha")])

    def _upload(self, md):
        v, i = md.arrays()
        vbo = self.ctx.buffer(v.tobytes())
        ibo = self.ctx.buffer(i.tobytes())
        vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 3f 1f", "in_pos", "in_norm", "in_col", "in_emit")], ibo)
        svao = self.ctx.vertex_array(self.sprog, [(vbo, "3f 28x", "in_pos")], ibo)
        return vao, svao

    def _meshes(self):
        run = self.run
        rng = np.random.default_rng(3)
        D = self.cfg["course"]["bar_depth"]
        self.bar_meshes = []
        for j, b in enumerate(run.bars):
            if b.kind != "bar":
                continue
            md, snow = MeshData(), MeshData()
            box(md, (0, 0, 0.01 + D / 2), EX, EY, EZ, b.hl, b.th / 2, D / 2, (1, 1, 1))
            # rounded snow cap along the front edge (outside the ball's z-range 0.08..0.28)
            k = max(3, int(b.hl * 14))
            for q in range(k):
                xx = -b.hl + 0.03 + (2 * b.hl - 0.06) * (q + 0.5) / k + rng.uniform(-0.01, 0.01)
                blob(snow, (xx, b.th / 2 + 0.002, D - 0.012), (rng.uniform(0.035, 0.06), rng.uniform(0.012, 0.02),
                                                                0.022), (1, 1, 1), nu=8, nv=5)
            col = PITCH_COL[b.pitch % 12]
            self.bar_meshes.append(dict(j=j, bar=b, vao=self._upload(md), snow=self._upload(snow), col=col,
                                        seed=float(rng.uniform(0, 30)), times=self.bar_hits.get(j, [])))
        # wall
        dec = Decor(run, seed=self.cfg.get("seed", 5))
        y0, y1 = dec.y0 - 4, dec.y1 + 4
        wall = MeshData()
        quad(wall, (0, (y0 + y1) / 2, 0), EX, EY, 9.0, (y1 - y0) / 2, EZ, col=(1, 1, 1))
        self.wall = self._upload(wall)
        mds = dec.build()
        self.box_mesh = self._gift_box(mds["def"], mds["snow"])
        self.decor = {k: self._upload(m) for k, m in mds.items() if m.v}
        self.ball = self._upload(self._sphere(run.R))

    def _sphere(self, r, nu=64, nv=40):
        md = MeshData()
        blob(md, (0, 0, 0), (r, r, r), (1, 1, 1), nu=nu, nv=nv)
        return md

    def _gift_box(self, md, snow):
        b = self.run.box
        ex = b.extra
        cx, fl, hw, hgt, wt = ex["cx"], ex["floor"], ex["hw"], ex["height"], ex["wall"]
        D = self.cfg["course"]["bar_depth"]
        red, rib = (0.70, 0.08, 0.10), GOLD
        box(md, (cx, fl - wt / 2, D / 2), EX, EY, EZ, hw + wt, wt / 2, D / 2, red)                     # floor
        for sx in (-1, 1):
            box(md, (cx + sx * (hw + wt / 2), fl + hgt / 2, D / 2), EX, EY, EZ, wt / 2, hgt / 2, D / 2, red)
            box(md, (cx + sx * (hw + wt / 2), fl + hgt / 2, D / 2), EX, EY, EZ, wt / 2 + 0.004, hgt / 2 + 0.002,
                0.03, rib)
        box(md, (cx, fl + hgt / 2, 0.02), EX, EY, EZ, hw, hgt / 2, 0.015, red)                        # back
        fh = 0.09
        box(md, (cx, fl + fh / 2, D - 0.015), EX, EY, EZ, hw + wt, fh / 2, 0.015, red)               # low front
        box(md, (cx, fl + fh / 2, D - 0.013), EX, EY, EZ, 0.03, fh / 2 + 0.003, 0.016, rib)
        # ribbon bow on the top corner of the back wall
        bx, by = cx + hw - 0.05, fl + hgt + 0.03
        blob(md, (bx - 0.07, by, 0.06), (0.08, 0.045, 0.03), rib)
        blob(md, (bx + 0.07, by, 0.06), (0.08, 0.045, 0.03), rib)
        blob(md, (bx, by, 0.07), (0.032, 0.032, 0.03), rib)
        box(md, (cx, fl + hgt / 2, 0.036), EX, EY, EZ, 0.03, hgt / 2 + 0.002, 0.004, rib)
        # tissue paper inside (soft liner)
        for k in range(7):
            blob(snow, (cx - hw + 2 * hw * (k + 0.5) / 7, fl + 0.005, 0.06 + 0.24 * ((k * 37) % 7) / 7),
                 (0.05, 0.012, 0.045), (1, 1, 1), nu=6, nv=4)
        # shelf under the box
        sw = hw + 0.35
        box(md, (cx, fl - wt - 0.025, D / 2 + 0.05), EX, EY, EZ, sw, 0.025, D / 2 + 0.05, WOOD)
        for dx in (-sw + 0.12, sw - 0.12):
            box(md, (cx + dx, fl - wt - 0.12, 0.12), EX, EY, EZ, 0.02, 0.08, 0.12, WOOD_D)
        return True

    # ------------------------------------------------------------------ camera
    def ball_at(self, t):
        """video time -> sim time (the loop whip shows the incoming ball of frame 0 again)."""
        if t > self.T - WHIP / FPS * 0.5:
            t = t - self.T
        p, a = self.run.state(t)
        return np.array([p[0], p[1], Z_BALL]), a

    def _basis(self):
        d = np.array([math.sin(self.yaw) * math.cos(self.pitch), math.sin(self.pitch),
                      math.cos(self.yaw) * math.cos(self.pitch)])
        up = np.array([math.sin(self.roll), math.cos(self.roll), 0.0])
        return d, up

    def _camera(self):
        n = self.n_frames
        P = np.zeros((n, 3))
        for k in range(n - WHIP):
            P[k] = self.ball_at(k / FPS)[0]
        P[n - WHIP:] = P[n - WHIP - 1]

        def smooth(a, sig):
            k = int(sig * 3 * FPS)
            x = np.arange(-k, k + 1) / FPS
            g = np.exp(-0.5 * (x / sig) ** 2)
            g /= g.sum()
            pad = np.concatenate([np.repeat(a[:1], k), a, np.repeat(a[-1:], k)])
            return np.convolve(pad, g, "valid")

        tx = smooth(P[:, 0] * 0.85, 0.55)
        tt = np.arange(n) / FPS
        off = -0.42 + 0.30 * np.clip((tt - (self.run.t_last - 0.6)) / 1.2, 0, 1) ** 2   # finale: box to the centre
        ty = smooth(P[:, 1] + off, 0.32)
        d, up = self._basis()
        corr = np.zeros((n, 2))
        for _ in range(4):                       # keep the ball inside the TikTok safe zone
            T = np.column_stack([tx + corr[:, 0], ty + corr[:, 1], np.full(n, Z_BALL)])
            err = np.zeros((n, 2))
            for k in range(0, n - WHIP):
                sx, sy = self.project(P[k], T[k], d, up)
                if sx < 210:
                    err[k, 0] = (sx - 210)
                elif sx > 870:
                    err[k, 0] = (sx - 870)
                if sy < 470:
                    err[k, 1] = -(sy - 470)
                elif sy > 1330:
                    err[k, 1] = -(sy - 1330)
            if not np.any(err):
                break
            upp = 2 * self.dist * math.tan(math.radians(self.fovy) / 2) / H     # world units per pixel
            corr[:, 0] += smooth(err[:, 0] * upp * 1.2, 0.18)
            corr[:, 1] += smooth(err[:, 1] * upp * 1.2, 0.18)
        T = np.column_stack([tx + corr[:, 0], ty + corr[:, 1], np.full(n, Z_BALL)])
        # loop whip: last frames fly back up to the opening shot
        a, b = T[n - WHIP - 1].copy(), T[0].copy()
        for k in range(WHIP):
            u = (k + 1) / WHIP
            e = u * u * (3 - 2 * u)
            T[n - WHIP + k] = a + (b - a) * e
        self.targets = T
        self.ball_track = P

    def project(self, p, tgt, d, up):
        eye = tgt + d * self.dist
        vp = perspective(self.fovy, W / H, 0.1, 60) @ look_at(eye, tgt, up)
        q = vp @ np.array([p[0], p[1], p[2], 1.0])
        q = q[:3] / q[3]
        return (q[0] * 0.5 + 0.5) * W, (1 - (q[1] * 0.5 + 0.5)) * H

    # ------------------------------------------------------------------ snow
    def _snow(self):
        rng = np.random.default_rng(11)
        n = 420
        self.flakes = dict(x=rng.uniform(-2.6, 2.6, n), y=rng.uniform(0, 7.0, n), z=rng.uniform(0.25, 3.2, n),
                           s=rng.uniform(0.010, 0.022, n), ph=rng.uniform(0, 6.28, n), v=rng.uniform(0.18, 0.34, n))
        self.puffs = []
        for t, m, kind, j in self.hits:
            b = self.run.bars[j]
            if b.kind != "bar":
                continue
            c = b.contact if abs(t - b.t_hit) < 1e-6 else b.extra.get("contact2", b.contact)
            k = 16 if kind == "melody" else 9
            self.puffs.append(dict(t=t, p=np.array([c[0], c[1], Z_BALL]), n=b.n, t_ax=b.t,
                                   r=rng.uniform(-1, 1, (k, 3)), sz=rng.uniform(0.010, 0.022, k),
                                   sp=rng.uniform(0.25, 0.9, k)))

    def particles(self, t, tgt):
        f = self.flakes
        yy = tgt[1] - 3.5 + np.mod(f["y"] - f["v"] * t - (tgt[1] - 3.5), 7.0)
        xx = tgt[0] + f["x"] + 0.06 * np.sin(t * 0.9 + f["ph"])
        pts = [np.column_stack([xx, yy, f["z"], f["s"], np.full(len(xx), 0.85)])]
        for pf in self.puffs:
            dt = t - pf["t"]
            if dt < 0 or dt > 1.1:
                continue
            r = pf["r"]
            dirs = pf["n"][None, :] * (0.6 + 0.4 * np.abs(r[:, 0:1])) + pf["t_ax"][None, :] * r[:, 1:2] * 0.9
            v0 = np.column_stack([dirs * pf["sp"][:, None], r[:, 2] * 0.35])
            drag = (1 - np.exp(-dt * 3.0)) / 3.0
            pos = pf["p"][None, :] + v0 * drag - np.array([0, 1.4, 0]) * (dt * dt * 0.5)
            pos[:, 2] = np.clip(pos[:, 2], 0.05, 0.9)
            a = np.clip(1.0 - dt / 1.1, 0, 1) ** 1.5
            pts.append(np.column_stack([pos, pf["sz"], np.full(len(pos), a)]))
        return np.vstack(pts).astype(np.float32)

    # ------------------------------------------------------------------ frame
    def _set(self, prog, **kw):
        for k, v in kw.items():
            if k in prog:
                if isinstance(v, np.ndarray) and v.ndim == 2:
                    prog[k].write(v.T.astype("f4").tobytes())
                else:
                    prog[k].value = tuple(float(x) for x in v) if isinstance(v, np.ndarray) else v

    def bar_model(self, bm, t):
        b = bm["bar"]
        ang = 0.0
        for th in bm["times"]:
            dt = t - th
            if 0 <= dt < 0.6:
                ang += math.radians(1.3) * math.exp(-dt * 9.0) * math.sin(2 * math.pi * 11.0 * dt)
        c, s = math.cos(ang), math.sin(ang)
        tx = b.t * c + b.n * s
        ny = -b.t * s + b.n * c
        M = np.eye(4, dtype=np.float32)
        M[:3, 0] = [tx[0], tx[1], 0]
        M[:3, 1] = [ny[0], ny[1], 0]
        M[:3, 2] = [0, 0, 1]
        M[:3, 3] = [b.c[0], b.c[1], 0]
        return M

    def render(self, t, tgt):
        ctx = self.ctx
        d, up = self._basis()
        eye = tgt + d * self.dist
        bp, ang = self.ball_at(t)
        Mb = np.eye(4, dtype=np.float32)
        Mb[:3, 3] = bp
        c, s = math.cos(ang), math.sin(ang)
        rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], np.float32)
        Mb[:3, :3] = rot
        # light: ortho box around the visible part, snapped to texels (no shimmering shadows)
        ext = 3.6
        L = self.L
        lv = look_at(tgt + L * 12, tgt, (0, 1, 0))
        texel = 2 * ext / SHADOW_RES
        o = lv[:3, :3] @ tgt + lv[:3, 3]
        lv[0, 3] -= o[0] - math.floor(o[0] / texel) * texel
        lv[1, 3] -= o[1] - math.floor(o[1] / texel) * texel
        light = ortho(-ext, ext, -ext, ext, 2, 26) @ lv
        near = [bm for bm in self.bar_meshes if abs(bm["bar"].c[1] - tgt[1]) < 5.0]
        I = np.eye(4, dtype=np.float32)
        # shadow pass
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        for name, m in self.decor.items():
            if name in ("paint", "window"):
                continue
            self._set(self.sprog, u_light=light, u_model=I)
            m[1].render()
        for bm in near:
            M = self.bar_model(bm, t)
            self._set(self.sprog, u_light=light, u_model=M)
            bm["vao"][1].render()
            bm["snow"][1].render()
        self._set(self.sprog, u_light=light, u_model=Mb)
        self.ball[1].render()
        # main pass
        self.msfbo.use()
        self.msfbo.clear(0.9, 0.85, 0.78, 1.0, depth=1.0)
        vp = perspective(self.fovy, W / H, 0.1, 60) @ look_at(eye, tgt, up)
        self.shadow_tex.use(0)
        self._set(self.prog, u_vp=vp, u_light=light, u_eye=eye.astype(np.float32), u_L=L.astype(np.float32),
                  u_suncol=self.suncol.astype(np.float32), u_shadow=0, u_texel=1.0 / SHADOW_RES,
                  u_ballrot=np.eye(3, dtype=np.float32))
        self._set(self.prog, u_model=I, u_mode=1, u_gloss=0.0)
        self.wall[0].render()
        modes = {"def": 0, "paint": 5, "window": 6, "snow": 7}
        for name, m in self.decor.items():
            self._set(self.prog, u_model=I, u_mode=modes[name], u_gloss=0.3)
            m[0].render()
        for bm in near:
            M = self.bar_model(bm, t)
            self._set(self.prog, u_model=M, u_mode=4, u_th=float(bm["bar"].th), u_seed=bm["seed"],
                      u_barcol=np.array(bm["col"], np.float32))
            bm["vao"][0].render()
            self._set(self.prog, u_mode=7)
            bm["snow"][0].render()
        self._set(self.prog, u_model=Mb, u_mode=2, u_gloss=1.0)
        self.ball[0].render()
        # snow particles
        data = self.particles(t, tgt)
        self.pts_buf.write(data.tobytes())
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        ctx.depth_mask = False
        self._set(self.pprog, u_vp=vp, u_scale=float(H) / (2 * math.tan(math.radians(self.fovy) / 2)))
        self.pts_vao.render(moderngl.POINTS, vertices=len(data))
        ctx.depth_mask = True
        ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(self.hdr_fbo, self.msfbo)
        return self.post()

    def post(self):
        ctx = self.ctx
        ctx.disable(moderngl.DEPTH_TEST)
        blooms = []
        for (ts, fbs, div) in self.small:
            fbs[0].use()
            self.hdr.use(0)
            self._set(self.bright, u_tex=0)
            self.quads["bright"].render(moderngl.TRIANGLE_STRIP)
            for _ in range(2):
                for a, b, dd in ((0, 1, (1.0 / (W // div), 0)), (1, 0, (0, 1.0 / (H // div)))):
                    fbs[b].use()
                    ts[a].use(0)
                    self._set(self.blur, u_tex=0, u_dir=dd)
                    self.quads["blur"].render(moderngl.TRIANGLE_STRIP)
            blooms.append(ts[0])
        self.out_fbo.use()
        self.hdr.use(0)
        blooms[0].use(1)
        blooms[1].use(2)
        self._set(self.final, u_tex=0, u_bloom=1, u_bloom2=2, u_seed=3.0)
        self.quads["final"].render(moderngl.TRIANGLE_STRIP)
        ctx.enable(moderngl.DEPTH_TEST)
        return np.frombuffer(self.out_fbo.read(components=4), np.uint8).reshape(H, W, 4)[::-1]

    def frame(self, k):
        t = k / FPS
        if k >= self.n_frames - WHIP:          # motion-blurred whip back to the start
            acc = np.zeros((H, W, 4), np.float32)
            subs = 6
            for s_ in range(subs):
                kk = k + s_ / subs - 0.5
                kf = int(math.floor(kk))
                u = kk - kf
                T0 = self.targets[min(max(kf, 0), self.n_frames - 1)]
                T1 = self.targets[min(max(kf + 1, 0), self.n_frames - 1)] if kf + 1 < self.n_frames else self.targets[0]
                acc += self.render(kk / FPS, T0 + (T1 - T0) * u)
            img = (acc / subs).astype(np.uint8)
        else:
            img = self.render(t, self.targets[k])
        return np.ascontiguousarray(img[..., [2, 1, 0, 3]]).tobytes()


# ----------------------------------------------------------------------------- audio
def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def pluck(f, dur=0.9):
    t = np.arange(int(dur * SR)) / SR
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 6)
    return s * np.exp(-t * 3.2) * np.minimum(1, t / 0.004)


def epiano(f, dur=1.2):
    t = np.arange(int(dur * SR)) / SR
    s = np.sin(2 * np.pi * f * t + 0.6 * np.sin(2 * np.pi * f * t) * np.exp(-t * 5))
    return s * np.exp(-t * 2.4) * np.minimum(1, t / 0.006)


def jingle(rng, dur=0.16):
    t = np.arange(int(dur * SR)) / SR
    s = np.zeros_like(t)
    for _ in range(7):
        f = rng.uniform(3800, 9500)
        s += np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t * rng.uniform(25, 45))
    n = rng.standard_normal(len(t))
    n = n - np.convolve(n, np.ones(6) / 6, "same")
    return (s * 0.18 + n * 0.5 * np.exp(-t * 60)) * np.minimum(1, t / 0.002)


def build_audio(fm: WallFilm):
    run, pl = fm.run, fm.run.pl
    mixer = Mixer(seconds=fm.T + 4)
    rng = np.random.default_rng(7)
    spb = pl.spb
    lead = fm.cfg["lead"]
    chords = pl.song["chords"].split()
    roots = {"C": 36, "F": 41, "G7": 43, "D7": 38, "Dm": 38}
    # ---- accompaniment (Jingle Bells is public domain; everything is synthesised here)
    for bar, ch in enumerate(chords):
        t0 = lead + bar * 4 * spb
        r = roots[ch]
        tones = WR.CHORD_TONES[ch]
        mixer.put(pluck(hz(r), 1.0), t0, 0.30)
        mixer.put(pluck(hz(r + 7), 1.0), t0 + 2 * spb, 0.24)
        for beat in (1, 3):
            for k, pc in enumerate(tones[:3]):
                m = 60 + pc if 60 + pc <= 67 else 48 + pc
                mixer.put(epiano(hz(m), 0.9), t0 + beat * spb + 0.004 * k, 0.07)
        for e in range(8):
            acc = 1.0 if e in (2, 6) else 0.55
            mixer.put(jingle(rng), t0 + e * spb / 2 + rng.normal(0, 0.003), 0.10 * acc)
    # ---- melody = the ball
    for t, m, kind, j in fm.hits:
        if run.bars[j].kind == "box":
            continue
        f = hz(m)
        if kind == "melody":
            mixer.put(mallet(f, 1.4, bright=0.9), t, 0.42)
            mixer.put(bell(f * 2, 1.4), t, 0.07)
        else:
            mixer.put(mallet(f, 0.7, bright=0.6), t, 0.18)
        mixer.put(thunk(170, 0.07, rng), t, 0.035)           # soft rubbery contact under the note
    # ---- finale: last note lands in the gift box
    tb = run.t_last
    mixer.put(mallet(hz(72), 2.2, bright=0.9), tb, 0.42)
    mixer.put(bell(hz(84), 2.2), tb, 0.09)
    for pc in (60, 64, 67):
        mixer.put(epiano(hz(pc), 1.8), tb + 0.01, 0.08)
    mixer.put(thunk(110, 0.18, rng), tb, 0.10)
    smp = run.segs[-1].samples                      # small re-bounces inside the box (from the simulation)
    vy = np.gradient(smp[:, 2], smp[:, 0])
    for k in range(1, len(vy)):
        if vy[k - 1] < -0.15 and vy[k] > 0.05 and smp[k, 0] > tb + 0.02:
            mixer.put(thunk(130, 0.1, rng), smp[k, 0], min(0.06, 0.03 * abs(vy[k - 1])))
    mixer.put(whoosh(0.45, 400, 3000, rng), fm.T - WHIP / FPS - 0.05, 0.04)
    mixer.peak = 0.86
    return mixer


def encode(fm: WallFilm, mixer: Mixer, out_path, frames=None):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = fm.n_frames if frames is None else frames
    dur = n / FPS
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        wav = os.path.join(tmp, "a.wav")
        mixer.write(wav, length=fm.T, wrap=True, peak=mixer.peak)
        tmpv = os.path.join(tmp, "v.mp4")
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
               "-profile:v", "high", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", "-t", f"{dur:.3f}", tmpv]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(n):
            p.stdin.write(fm.frame(i))
        p.stdin.close()
        err = p.stderr.read().decode(errors="replace")
        if p.wait() != 0:
            raise RuntimeError(err)
        os.replace(tmpv, out_path)
    return out_path
