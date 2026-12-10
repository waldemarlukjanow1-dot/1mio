"""Renderer for the 3D parkour probe "NEON RAIL RUN" (15 s, 1080x1920, 60 fps).

Headless OpenGL (moderngl + EGL, works on llvmpipe): shadow map, procedural environment
reflections (chrome ball), emissive neon + bloom, ACES tone mapping, 4x MSAA.
Physics: track3d (rolling ball on a banked spline track, loop, real flight + cup collisions).
Camera: blended shots (chase / loop side view / blade near-miss / wide jump / cup orbit) and a
whip-pan with motion blur back to the first frame -> seamless loop.
"""
from __future__ import annotations

import colorsys
import math

import cairo
import moderngl
import numpy as np

from butterfly.parkour import track3d as T3
from butterfly.satisfy.common import (FPS, H, N_FRAMES, SR, W, Mixer, bell, ease, ease_out, glass_tick,
                                      major_hz, thunk, tick, whoosh)

WHIP = 36
SLOW = 0.5
TITLE = "CAN IT MAKE THE JUMP?"
FOVY = 52.0


# ----------------------------------------------------------------------------- math
def perspective(fovy, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fovy) / 2)
    m = np.zeros((4, 4), np.float32)
    m[0, 0], m[1, 1] = f / aspect, f
    m[2, 2], m[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def ortho(l, r, b, t, n, f):
    m = np.eye(4, dtype=np.float32)
    m[0, 0], m[1, 1], m[2, 2] = 2 / (r - l), 2 / (t - b), -2 / (f - n)
    m[0, 3], m[1, 3], m[2, 3] = -(r + l) / (r - l), -(t + b) / (t - b), -(f + n) / (f - n)
    return m


def look_at(eye, target, up=(0, 1, 0)):
    eye, target, up = (np.asarray(v, np.float64) for v in (eye, target, up))
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4, dtype=np.float32)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def rodrigues(axis, ang):
    n = np.linalg.norm(axis)
    if n < 1e-12:
        return np.eye(3)
    k = axis / n
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def smoothstep(a, b, x):
    return ease((x - a) / (b - a)) if b != a else float(x >= a)


# ----------------------------------------------------------------------------- shaders
VS = """
#version 330
uniform mat4 u_vp; uniform mat4 u_model; uniform mat4 u_light;
in vec3 in_pos; in vec3 in_norm; in vec3 in_col; in float in_emit;
out vec3 v_pos; out vec3 v_norm; out vec3 v_col; out float v_emit; out vec4 v_ls; out vec3 v_obj;
void main(){
  vec4 wp = u_model * vec4(in_pos, 1.0);
  v_pos = wp.xyz; v_norm = mat3(u_model) * in_norm; v_col = in_col; v_emit = in_emit; v_obj = in_pos;
  v_ls = u_light * wp;
  gl_Position = u_vp * wp;
}"""

FS = """
#version 330
uniform vec3 u_eye; uniform vec3 u_sun; uniform sampler2DShadow u_shadow;
uniform int u_mode; uniform float u_metal; uniform float u_gloss; uniform float u_emit_gain;
uniform mat3 u_ballrot; uniform vec3 u_fog; uniform float u_time; uniform float u_cupglow;
in vec3 v_pos; in vec3 v_norm; in vec3 v_col; in float v_emit; in vec4 v_ls; in vec3 v_obj;
out vec4 f_col;

vec3 env(vec3 r){
  float y = r.y;
  vec3 sky = mix(vec3(0.05,0.02,0.10), vec3(0.20,0.06,0.32), smoothstep(-0.1, 0.6, y));
  sky += vec3(1.0,0.35,0.75) * 1.6 * exp(-abs(y - 0.03) * 22.0);          // horizon neon band
  sky += vec3(0.25,0.85,1.0) * 3.0 * smoothstep(0.92, 0.985, y);           // top soft box
  float a = atan(r.z, r.x);
  sky += vec3(0.3,0.9,1.0) * 2.2 * smoothstep(0.96, 0.995, cos(a*3.0)) * smoothstep(0.05, 0.35, y) * smoothstep(0.75,0.4,y);
  if (y < 0.0) sky = mix(sky, vec3(0.02,0.01,0.04), smoothstep(0.0, -0.15, y));
  return sky;
}

float shadow(){
  vec3 p = v_ls.xyz / v_ls.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0) return 1.0;
  float s = 0.0; vec2 tx = vec2(1.0/2048.0);
  for (int i=-1;i<=1;i++) for (int j=-1;j<=1;j++) s += texture(u_shadow, vec3(p.xy + vec2(i,j)*tx*1.3, p.z - 0.0012));
  return s / 9.0;
}

void main(){
  vec3 N = normalize(v_norm); if (!gl_FrontFacing) N = -N;
  vec3 V = normalize(u_eye - v_pos);
  vec3 L = normalize(-u_sun);
  vec3 base = v_col; float metal = u_metal; float gloss = u_gloss; vec3 emit = v_col * v_emit * u_emit_gain;
  if (u_mode == 1) {                         // floor: dark glossy + neon grid
    vec2 g = v_pos.xz;
    vec2 w = fwidth(g);
    vec2 l = abs(fract(g - 0.5) - 0.5) / w;
    float line = 1.0 - min(min(l.x, l.y), 1.0);
    vec2 l5 = abs(fract(g / 5.0 - 0.5) - 0.5) / (w / 5.0);
    float line5 = 1.0 - min(min(l5.x, l5.y), 1.0);
    float fade = exp(-length(v_pos - u_eye) * 0.045);
    base = vec3(0.025, 0.02, 0.04);
    emit = (vec3(0.45,0.15,0.75) * line * 0.6 + vec3(0.2,0.8,1.0) * line5 * 0.9) * fade;
  } else if (u_mode == 2) {                  // ball: chrome with two coloured bands (shows rotation)
    vec3 o = u_ballrot * normalize(v_obj);
    float band = smoothstep(0.20, 0.16, abs(o.y)) ;
    float band2 = smoothstep(0.12, 0.08, abs(o.x));
    base = mix(vec3(0.95,0.95,1.0), vec3(1.0,0.25,0.55), band);
    base = mix(base, vec3(0.2,0.9,1.0), band2 * (1.0 - band));
    metal = mix(1.0, 0.35, max(band, band2));
  } else if (u_mode == 3) {                  // cup glow rim pulse
    emit *= u_cupglow;
  }
  float sh = shadow();
  vec3 H = normalize(L + V);
  float ndl = max(dot(N, L), 0.0);
  vec3 sunc = vec3(1.0, 0.93, 0.85) * 1.5;
  vec3 hemi = mix(vec3(0.05,0.03,0.08), vec3(0.18,0.14,0.30), N.y * 0.5 + 0.5);
  vec3 diff = base * (ndl * sh * sunc + hemi);
  float shin = mix(8.0, 300.0, gloss);
  vec3 spec = sunc * pow(max(dot(N, H), 0.0), shin) * (0.2 + 0.8 * gloss) * sh;
  vec3 R = reflect(-V, N);
  float fres = pow(1.0 - max(dot(N, V), 0.0), 5.0);
  vec3 refl = env(R);
  vec3 col = mix(diff, refl * base, metal) + spec + refl * mix(0.04, 1.0, fres) * gloss * (1.0 - metal) ;
  col += emit;
  if (u_mode == 1) col = diff + emit + refl * fres * 0.12 + spec * 0.2;
  float d = length(v_pos - u_eye);
  float fogk = 1.0 - exp(-d * 0.028);
  col = mix(col, u_fog, fogk * 0.85);
  f_col = vec4(col, 1.0);
}"""

VS_SHADOW = """
#version 330
uniform mat4 u_light; uniform mat4 u_model;
in vec3 in_pos;
void main(){ gl_Position = u_light * u_model * vec4(in_pos, 1.0); }"""
FS_SHADOW = """
#version 330
void main(){}"""

VS_PTS = """
#version 330
uniform mat4 u_vp; uniform float u_scale;
in vec3 in_pos; in vec3 in_col; in float in_size;
out vec3 v_col;
void main(){ vec4 p = u_vp * vec4(in_pos, 1.0); gl_Position = p; gl_PointSize = u_scale * in_size / p.w; v_col = in_col; }"""
FS_PTS = """
#version 330
in vec3 v_col; out vec4 f_col;
void main(){ vec2 d = gl_PointCoord - 0.5; float a = exp(-dot(d,d)*18.0); f_col = vec4(v_col * a * 3.0, 1.0); }"""

VS_QUAD = """
#version 330
in vec2 in_pos; out vec2 uv;
void main(){ uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }"""
FS_SKY = """
#version 330
in vec2 uv; out vec4 f_col;
void main(){
  vec3 top = vec3(0.03,0.01,0.07), mid = vec3(0.16,0.04,0.24), hor = vec3(0.45,0.10,0.40);
  float y = uv.y;
  vec3 c = mix(hor, mid, smoothstep(0.25, 0.55, y));
  c = mix(c, top, smoothstep(0.55, 1.0, y));
  f_col = vec4(c, 1.0);
}"""
FS_BRIGHT = """
#version 330
uniform sampler2D u_tex; in vec2 uv; out vec4 f_col;
void main(){ vec3 c = texture(u_tex, uv).rgb; float l = max(max(c.r,c.g),c.b); f_col = vec4(c * smoothstep(0.9, 2.0, l), 1.0); }"""
FS_BLUR = """
#version 330
uniform sampler2D u_tex; uniform vec2 u_dir; in vec2 uv; out vec4 f_col;
void main(){
  float w[5] = float[](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
  vec3 c = texture(u_tex, uv).rgb * w[0];
  for (int i=1;i<5;i++){ c += texture(u_tex, uv + u_dir*float(i)).rgb*w[i]; c += texture(u_tex, uv - u_dir*float(i)).rgb*w[i]; }
  f_col = vec4(c, 1.0);
}"""
FS_FINAL = """
#version 330
uniform sampler2D u_tex; uniform sampler2D u_bloom; uniform sampler2D u_bloom2; uniform float u_seed;
in vec2 uv; out vec4 f_col;
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14), 0.0, 1.0); }
float hash(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233)) + u_seed) * 43758.5453); }
void main(){
  vec3 c = texture(u_tex, uv).rgb + texture(u_bloom, uv).rgb * 0.55 + texture(u_bloom2, uv).rgb * 0.45;
  c = aces(c * 1.05);
  vec2 d = uv - vec2(0.5, 0.52);
  c *= 1.0 - 0.45 * smoothstep(0.35, 0.85, length(d * vec2(1.0, 0.75)));
  c = pow(c, vec3(1.0/2.2));
  c += (hash(uv * 1000.0) + hash(uv * 1731.0) - 1.0) / 255.0;
  f_col = vec4(c, 1.0);
}"""


# ----------------------------------------------------------------------------- geometry
class MeshData:
    def __init__(self):
        self.v, self.i = [], []

    def add(self, verts, idx):
        base = sum(len(x) for x in self.v)
        self.v.append(np.asarray(verts, np.float32))
        self.i.append(np.asarray(idx, np.int32) + base)

    def arrays(self):
        return np.concatenate(self.v), np.concatenate(self.i)


def _vert(p, n, c, e):
    return np.concatenate([p, n, c, [e]])


def sweep(md, centers, frames, profile, col_fn, emit, closed=False):
    """Sweep a 2D profile [(a, b, na, nb)] along centres with frames (R, U): p = c + a*R + b*U."""
    rows = []
    for k, (c, (R, U)) in enumerate(zip(centers, frames)):
        col = col_fn(k)
        rows.append([_vert(c + a * R + b * U, na * R + nb * U, col, emit) for a, b, na, nb in profile])
    m = len(profile)
    verts = [v for r in rows for v in r]
    idx = []
    for k in range(len(rows) - 1):
        for j in range(m - (0 if closed else 1)):
            j2 = (j + 1) % m
            a, b, c2, d = k * m + j, k * m + j2, (k + 1) * m + j, (k + 1) * m + j2
            idx += [a, c2, b, b, c2, d]
    md.add(verts, idx)


def circle_profile(r, n=10):
    return [(r * math.cos(2 * math.pi * j / n), r * math.sin(2 * math.pi * j / n),
             math.cos(2 * math.pi * j / n), math.sin(2 * math.pi * j / n)) for j in range(n)]


def cylinder(md, p0, p1, r, col, emit=0.0, n=12):
    d = np.asarray(p1, float) - np.asarray(p0, float)
    t = d / np.linalg.norm(d)
    a = np.cross(t, [0, 0, 1.0] if abs(t[2]) < 0.9 else [1.0, 0, 0])
    a /= np.linalg.norm(a)
    b = np.cross(t, a)
    sweep(md, [np.asarray(p0, float), np.asarray(p1, float)], [(a, b), (a, b)], circle_profile(r, n),
          lambda k: col, emit, closed=True)


def sphere(md, r, col, nu=48, nv=32, emit=0.0):
    verts, idx = [], []
    for i in range(nv + 1):
        th = math.pi * i / nv
        for j in range(nu + 1):
            ph = 2 * math.pi * j / nu
            n = np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)])
            verts.append(_vert(n * r, n, col, emit))
    for i in range(nv):
        for j in range(nu):
            a, b = i * (nu + 1) + j, i * (nu + 1) + j + 1
            c, d = a + nu + 1, b + nu + 1
            idx += [a, c, b, b, c, d]
    md.add(verts, idx)


def torus_arc(md, centre, R_ax, U_ax, T_ax, rad, tube, col, emit, a0=-0.15, a1=math.pi + 0.15, n=40):
    pts, frs = [], []
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        dirv = math.cos(a) * R_ax + math.sin(a) * U_ax
        pts.append(centre + dirv * rad)
        frs.append((dirv, T_ax))
    sweep(md, pts, frs, circle_profile(tube, 8), lambda k: col, emit, closed=True)


def neon_col(u):
    h = 0.52 + 0.33 * u
    return np.array(colorsys.hsv_to_rgb(h % 1.0, 0.85, 1.0))


# ----------------------------------------------------------------------------- scene
class Scene:
    def __init__(self):
        self.run = T3.full_run()
        tr = self.run["track"]
        self.tr = tr
        rec = self.run["rec"]
        self.rt = np.array([r[0] for r in rec])
        self.rp = np.array([r[1] for r in rec])
        self.rv = np.array([r[2] for r in rec])
        self.ron = np.array([r[3] for r in rec])
        self.rs = np.array([r[4] for r in rec])
        self.ru = np.array([r[5] for r in rec])
        # ball orientation (rolling without slipping: w = U x v / R, then free spin in the air)
        rots = np.empty((len(rec), 3, 3))
        Rm = np.eye(3)
        w = np.zeros(3)
        dt = T3.SIM_DT
        for k in range(len(rec)):
            rots[k] = Rm
            if self.ron[k] or (self.rs[k] < 0 and abs(self.rv[k][1]) < 0.05):
                w = np.cross(self.ru[k], self.rv[k]) / T3.BALL_R
            Rm = rodrigues(w, np.linalg.norm(w) * dt) @ Rm
        self.rots = rots
        ev = self.run["events"]
        self.t_launch = next(e[0] for e in ev if e[1] == "launch")
        self.t_rim = self.run["t_rim"]
        self.t_land = next(e[0] for e in ev if e[1] in ("cup_wall", "cup_floor"))
        self.t_loop = next(e[0] for e in ev if e[1] == "enter_loop")
        self.t_blade_in = next(e[0] for e in ev if e[1] == "enter_blade")
        # blade: mid of the blade straight; swings across the track, passes 0.17 s behind the ball
        idx = [i for i, tg in enumerate(tr["tags"]) if tg == "blade"]
        bi = idx[len(idx) // 2]
        self.blade_s = tr["s"][bi]
        self.blade_p, self.blade_T, self.blade_U = tr["P"][bi], tr["T"][bi], tr["U"][bi]
        self.t_blade = float(np.interp(self.blade_s, self.rs[self.ron], self.rt[self.ron]))
        self.blade_phase = self.t_blade + 0.14
        self.cup = self.run["cup"]
        self.launch_p = tr["P"][-1]

    def state(self, s):
        """Ball position + rotation at sim time s."""
        k = int(np.clip(np.searchsorted(self.rt, s) - 1, 0, len(self.rt) - 2))
        u = (s - self.rt[k]) / max(1e-9, self.rt[k + 1] - self.rt[k])
        u = min(max(u, 0.0), 1.0)
        return self.rp[k] * (1 - u) + self.rp[k + 1] * u, self.rots[k], self.rv[k]

    def blade_angle(self, s):
        return 0.95 * math.sin(2.4 * (s - self.blade_phase))


PH0 = 30.0     # trough profile starts 30 deg below horizontal -> walls end below the ball centre (ball visible)


def build_static(sc: Scene):
    tr = sc.tr
    md = MeshData()
    step = 4
    P, Tt, U = tr["P"][::step], tr["T"][::step], tr["U"][::step]
    n = len(P)
    rc = 0.19
    Rv = np.cross(Tt, U)
    centres = P + U * (rc - T3.BALL_R)
    frames = list(zip(Rv, U))
    prof = []
    for j in range(15):
        ph = math.radians(PH0 + (180 - 2 * PH0) * j / 14)
        prof.append((rc * math.cos(ph), -rc * math.sin(ph), -math.cos(ph), math.sin(ph)))
    sweep(md, centres, frames, prof, lambda k: np.array([0.16, 0.17, 0.22]), 0.0)
    # outer shell (slightly bigger, gives thickness)
    prof2 = [(a * 1.12, b * 1.12, -na, -nb) for a, b, na, nb in prof]
    sweep(md, centres, frames, prof2, lambda k: np.array([0.08, 0.08, 0.11]), 0.0)
    neon = MeshData()
    for side in (PH0, 180 - PH0):
        ph = math.radians(side)
        lip = centres + rc * 1.06 * (math.cos(ph) * Rv - math.sin(ph) * U)
        fr = list(zip(Rv, U))
        sweep(neon, lip, fr, circle_profile(0.024, 8), lambda k: neon_col(k / n), 2.6, closed=True)
    # ribs every 0.5 units
    ribs = MeshData()
    s_all = tr["s"]
    for sv in np.arange(0.6, s_all[-1] - 0.2, 0.5):
        i = int(np.searchsorted(s_all, sv))
        c = tr["P"][i] + tr["U"][i] * (rc - T3.BALL_R)
        R_ = np.cross(tr["T"][i], tr["U"][i])
        pts, frs = [], []
        for j in range(17):
            ph = math.radians(PH0 + (180 - 2 * PH0) * j / 16)
            d = math.cos(ph) * R_ - math.sin(ph) * tr["U"][i]
            pts.append(c + d * rc * 1.16)
            frs.append((d, tr["T"][i]))
        sweep(ribs, pts, frs, circle_profile(0.018, 6), lambda k: np.array([0.35, 0.36, 0.45]), 0.25, closed=True)
    # supports
    sup = MeshData()
    last = -9
    for i in range(0, len(tr["P"]), 10):
        if tr["tags"][i] == "loop" or tr["U"][i][1] < 0.6 or tr["s"][i] - last < 1.7:
            continue
        top = tr["P"][i] - tr["U"][i] * (T3.BALL_R + 0.24)
        cylinder(sup, top, [top[0], 0.0, top[2]], 0.04, np.array([0.12, 0.12, 0.16]))
        last = tr["s"][i]
    # loop support frame
    li = [i for i, tg in enumerate(tr["tags"]) if tg == "loop"]
    lb = tr["P"][li[0]]
    for off in (-0.45, 0.45 + 0.55):
        q = lb + np.cross(tr["T"][li[0]], tr["U"][li[0]]) * off
        cylinder(sup, [q[0], q[1] - 0.3, q[2]], [q[0], 0, q[2]], 0.05, np.array([0.12, 0.12, 0.16]))
    # neon arches: start, loop entry, blade, kicker lip
    for s_mark, hue in ((2.6, 0.52), (sc.tr["s"][li[0]] - 0.6, 0.62), (s_all[-1] - 0.05, 0.12)):
        i = int(np.searchsorted(s_all, s_mark))
        c = tr["P"][i]
        R_ = np.cross(tr["T"][i], tr["U"][i])
        col = np.array(colorsys.hsv_to_rgb(hue, 0.8, 1.0))
        torus_arc(neon, c, R_, tr["U"][i], tr["T"][i], 0.48, 0.03, col, 3.0)
    # start tower
    p0 = tr["P"][0]
    # cup + pedestal
    cup = MeshData()
    cx, cy, cz = sc.cup
    rim_y = cy
    floor_y = rim_y - T3.CUP_DEPTH
    rin, rout = T3.CUP_R_IN, T3.CUP_R_IN + 0.06
    gold = np.array([1.0, 0.66, 0.16])
    prof_out = [(rout, floor_y - 0.06, 1, 0), (rout, rim_y, 1, 0)]
    for r_, nrm in ((rout, 1), (rin, -1)):
        pts, frs = [], []
        for j in range(49):
            a = 2 * math.pi * j / 48
            d = np.array([math.cos(a), 0, math.sin(a)])
            pts.append(np.array([cx, 0, cz]))
            frs.append((d, np.array([0, 1.0, 0])))
        rows = []
        verts = []
        for j in range(49):
            a = 2 * math.pi * j / 48
            d = np.array([math.cos(a), 0, math.sin(a)])
            for y in (floor_y - (0.06 if nrm > 0 else 0), rim_y):
                verts.append(_vert(np.array([cx, y, cz]) + d * r_, d * nrm, gold, 0.0))
        idx = []
        for j in range(48):
            a, b, c2, d2 = 2 * j, 2 * j + 1, 2 * j + 2, 2 * j + 3
            idx += [a, c2, b, b, c2, d2]
        cup.add(verts, idx)
    # cup floor disc
    verts = [_vert(np.array([cx, floor_y, cz]), np.array([0, 1.0, 0]), gold * 0.5, 0.0)]
    for j in range(49):
        a = 2 * math.pi * j / 48
        verts.append(_vert(np.array([cx + rin * math.cos(a), floor_y, cz + rin * math.sin(a)]), np.array([0, 1.0, 0]), gold * 0.5, 0.0))
    cup.add(verts, [x for j in range(48) for x in (0, j + 1, j + 2)])
    cylinder(sup, [cx, floor_y - 0.06, cz], [cx, 0, cz], 0.12, np.array([0.14, 0.14, 0.19]))
    rim = MeshData()
    pts, frs = [], []
    for j in range(65):
        a = 2 * math.pi * j / 64
        d = np.array([math.cos(a), 0, math.sin(a)])
        pts.append(np.array([cx, rim_y, cz]) + d * (rin + 0.03))
        frs.append((d, np.array([0, 1.0, 0])))
    sweep(rim, pts, frs, circle_profile(0.03, 8), lambda k: gold, 2.5, closed=True)
    # floor
    fl = MeshData()
    F = 80
    fl.add([_vert(np.array([x, 0, z]), np.array([0, 1.0, 0]), np.array([0.03, 0.02, 0.05]), 0.0)
            for x, z in ((-F, -F), (F, -F), (-F, F), (F, F))], [0, 2, 1, 1, 2, 3])
    return {"track": md, "neon": neon, "ribs": ribs, "sup": sup, "cup": cup, "rim": rim, "floor": fl}


def blade_mesh():
    md = MeshData()
    arm = 1.25
    cylinder(md, [0, 0, 0], [0, -arm, 0], 0.025, np.array([0.5, 0.5, 0.56]))
    # axe blade: half disc in the swing plane (local x = swing direction, y = up, z = track direction)
    verts, idx = [], []
    th = 0.035
    n = 24
    for side in (-1, 1):
        base = len(verts)
        verts.append(_vert(np.array([0, -arm + 0.05, side * th]), np.array([0, 0, side]), np.array([0.8, 0.82, 0.9]), 0.0))
        for j in range(n + 1):
            a = math.pi * (0.15 + 0.7 * j / n)
            verts.append(_vert(np.array([math.cos(a) * 0.55 * (-1), -arm - math.sin(a) * 0.38 + 0.05, side * th * 0.4]),
                               np.array([0, 0, side]), np.array([0.92, 0.94, 1.0]), 0.08))
        for j in range(n):
            idx += [base, base + j + 1, base + j + 2]
    md.add(verts, idx)
    edge = MeshData()
    pts, frs = [], []
    for j in range(n + 1):
        a = math.pi * (0.15 + 0.7 * j / n)
        pts.append(np.array([-math.cos(a) * 0.55, -arm - math.sin(a) * 0.38 + 0.05, 0]))
        frs.append((np.array([0, 0, 1.0]), np.array([math.cos(a), math.sin(a), 0])))
    sweep(edge, pts, frs, circle_profile(0.02, 6), lambda k: np.array([1.0, 0.15, 0.25]), 4.5, closed=True)
    return md, edge


# ----------------------------------------------------------------------------- renderer
class Renderer:
    def __init__(self):
        self.sc = Scene()
        sc = self.sc
        self.ctx = moderngl.create_standalone_context(backend="egl")
        ctx = self.ctx
        ctx.enable(moderngl.DEPTH_TEST | moderngl.PROGRAM_POINT_SIZE)
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.sprog = ctx.program(vertex_shader=VS_SHADOW, fragment_shader=FS_SHADOW)
        self.pprog = ctx.program(vertex_shader=VS_PTS, fragment_shader=FS_PTS)
        self.sky = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_SKY)
        self.bright = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BRIGHT)
        self.blur = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BLUR)
        self.final = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_FINAL)
        quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32).tobytes())
        self.quads = {k: ctx.vertex_array(p, [(quad, "2f", "in_pos")]) for k, p in
                      (("sky", self.sky), ("bright", self.bright), ("blur", self.blur), ("final", self.final))}
        self.meshes = {}
        for name, md in build_static(sc).items():
            self._upload(name, md)
        ball = MeshData()
        sphere(ball, T3.BALL_R, np.array([1, 1, 1.0]))
        self._upload("ball", ball)
        bm, be = blade_mesh()
        self._upload("blade", bm)
        self._upload("blade_edge", be)
        # targets
        self.msfbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((W, H), 4, samples=4, dtype="f2")],
                                     depth_attachment=ctx.depth_renderbuffer((W, H), samples=4))
        self.hdr = ctx.texture((W, H), 4, dtype="f2")
        self.hdr_fbo = ctx.framebuffer(color_attachments=[self.hdr])
        self.small = []
        for div in (4, 8):
            ts = [ctx.texture((W // div, H // div), 4, dtype="f2") for _ in range(2)]
            for t_ in ts:
                t_.filter = (moderngl.LINEAR, moderngl.LINEAR)
                t_.repeat_x = t_.repeat_y = False
            self.small.append((ts, [ctx.framebuffer(color_attachments=[t_]) for t_ in ts], div))
        self.hdr.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.out_tex = ctx.texture((W, H), 4)
        self.out_fbo = ctx.framebuffer(color_attachments=[self.out_tex])
        self.shadow_tex = ctx.depth_texture((2048, 2048))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.pts_buf = ctx.buffer(reserve=4 * 7 * 400)
        self.pts_vao = ctx.vertex_array(self.pprog, [(self.pts_buf, "3f 3f 1f", "in_pos", "in_col", "in_size")])
        # light
        P = sc.tr["P"]
        allp = np.vstack([P, sc.cup[None, :], [[sc.cup[0], 0, sc.cup[2]]]])
        ctr = (allp.min(0) + allp.max(0)) / 2
        self.sun = np.array([-0.35, -1.0, -0.25])
        self.sun /= np.linalg.norm(self.sun)
        lv = look_at(ctr - self.sun * 20, ctr, (0, 0, 1) if abs(self.sun[1]) > 0.99 else (0, 1, 0))
        ext = np.linalg.norm(allp.max(0) - allp.min(0)) / 2 + 1
        self.light = ortho(-ext, ext, -ext, ext, 1, 45) @ lv
        # time + camera
        self.smap = self._time_map()
        self.v_land = float(np.interp(sc.t_land, self.smap, np.arange(N_FRAMES) / FPS))
        self.t_cut = sc.t_blade - 0.3
        self.cams = self._camera_track()
        self.sparks = self._make_sparks()
        self.overlay = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)

    def _upload(self, name, md):
        v, i = md.arrays()
        vbo = self.ctx.buffer(v.tobytes())
        ibo = self.ctx.buffer(i.tobytes())
        vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 3f 1f", "in_pos", "in_norm", "in_col", "in_emit")], ibo)
        svao = self.ctx.vertex_array(self.sprog, [(vbo, "3f 28x", "in_pos")], ibo)
        self.meshes[name] = (vao, svao)

    # --------------------------------------------------------------- timing
    def _time_map(self):
        sc = self.sc
        a, b = sc.t_launch - 0.05, sc.t_rim + 0.06

        def speed(s):
            if s < a - 0.15:
                return 1.0
            if s < a:
                return 1 - (1 - SLOW) * ease((s - a + 0.15) / 0.15)
            if s < b:
                return SLOW
            if s < b + 0.2:
                return SLOW + (1 - SLOW) * ease((s - b) / 0.2)
            return 1.0
        out, s = [], 0.0
        for _ in range(N_FRAMES):
            out.append(s)
            s += speed(s) / FPS
        return np.array(out)

    # --------------------------------------------------------------- camera
    def _camera_track(self):
        sc = self.sc
        n_act = N_FRAMES - WHIP
        tr = sc.tr
        li = [i for i, tg in enumerate(tr["tags"]) if tg == "loop"]
        loop_c = tr["P"][li].mean(0)
        loop_R = np.cross(tr["T"][li[0]], tr["U"][li[0]])
        loop_F = tr["T"][li[0]] / np.linalg.norm(tr["T"][li[0]])
        fl = sc.cup - sc.launch_p
        fl[1] = 0
        fl /= np.linalg.norm(fl)
        side = np.cross(fl, [0, 1.0, 0])
        mid = (sc.cup + sc.launch_p) / 2
        # smoothed tangent for the chase cam
        Ts = tr["T"].copy()
        k = np.exp(-0.5 * (np.arange(-150, 151) / 60.0) ** 2)
        k /= k.sum()
        for d in range(3):
            Ts[:, d] = np.convolve(np.pad(Ts[:, d], 150, mode="edge"), k, "valid")
        eyes, tgts = [], []
        for f in range(N_FRAMES):
            s = self.smap[min(f, n_act - 1)]
            bp, _, _ = sc.state(s)
            sv = float(np.interp(s, sc.rt[sc.ron], sc.rs[sc.ron])) if s < sc.t_launch else tr["s"][-1]
            lag = 0.42
            if s >= lag:
                trail = sc.state(s - lag)[0]
            else:
                trail = tr["P"][0] - (Ts[0] * np.array([1, 0, 1])) / np.linalg.norm(Ts[0] * np.array([1, 0, 1])) * (lag - s) * 3.0
            i = int(np.clip(np.searchsorted(tr["s"], sv), 0, len(tr["s"]) - 1))
            t_ = Ts[i].copy()
            t_[1] = 0
            t_ /= np.linalg.norm(t_)
            r_ = np.cross(t_, [0, 1.0, 0])
            r_ /= np.linalg.norm(r_)
            shots = {
                "chase": (trail + np.array([0, 0.95, 0]) + r_ * 0.45, bp + t_ * 1.0 - np.array([0, 0.2, 0])),
                "loop": (loop_c - loop_R * 3.1 + np.array([0, 0.35, 0]) + loop_F * float(np.dot(bp - loop_c, loop_F)) * 0.5,
                         bp * 0.6 + loop_c * 0.4),
                "blade": (bp - t_ * 1.0 + np.array([0, 0.48, 0]) + r_ * 0.15, bp + t_ * 1.6 + np.array([0, 0.3, 0])),
                "jump": (bp - fl * 2.1 + side * 0.6 + np.array([0, 0.95, 0]), bp * 0.5 + sc.cup * 0.5),
                "cup": (sc.cup + side * 1.9 + np.array([0, 1.15, 0]) - fl * 0.9, sc.cup + np.array([0, -0.1, 0])),
            }
            tl, tb, tla, tland = sc.t_loop, sc.t_blade, sc.t_launch, sc.t_land
            w = {
                "chase": 1.0,
                "loop": smoothstep(tl - 0.6, tl - 0.1, s) * float(s < self.t_cut),
                "blade": float(s >= self.t_cut) * (1 - smoothstep(tb + 0.3, tb + 0.8, s)),
                "jump": smoothstep(tla - 0.5, tla - 0.05, s),
                "cup": smoothstep(tland + 0.25, tland + 1.4, s),
            }
            e, g = shots["chase"]
            for key in ("loop", "blade", "jump", "cup"):
                e = e * (1 - w[key]) + shots[key][0] * w[key]
                g = g * (1 - w[key]) + shots[key][1] * w[key]
            if s > tland:   # slow orbit around the cup
                a = (s - tland) * 0.25
                rel = e - sc.cup
                e = sc.cup + rodrigues(np.array([0, 1.0, 0]), a * w["cup"]) @ rel
            eyes.append(e)
            tgts.append(g)
        eyes, tgts = np.array(eyes), np.array(tgts)
        cut = int(np.searchsorted(self.smap, self.t_cut))

        def smooth(a, sig):
            kk = np.exp(-0.5 * (np.arange(-3 * sig, 3 * sig + 1) / sig) ** 2)
            kk /= kk.sum()
            out = np.empty_like(a)
            for lo, hi in ((0, cut), (cut, len(a))):      # hard cut: smooth each shot on its own
                for d in range(3):
                    out[lo:hi, d] = np.convolve(np.pad(a[lo:hi, d], 3 * sig, mode="edge"), kk, "valid")
            return out
        return smooth(eyes, 9), smooth(tgts, 5)

    # --------------------------------------------------------------- sparks
    def _make_sparks(self, n=220):
        rng = np.random.default_rng(4)
        out = []
        for _ in range(n):
            a = rng.uniform(0, 2 * math.pi)
            up = rng.uniform(1.6, 3.6)
            hor = rng.uniform(0.3, 1.4)
            hue = rng.choice([0.12, 0.52, 0.9, 0.14])
            out.append((np.array([math.cos(a) * hor, up, math.sin(a) * hor]),
                        np.array(colorsys.hsv_to_rgb(hue, 0.7, 1.0)), rng.uniform(0.6, 1.4), rng.uniform(0, 0.25)))
        return out

    def _spark_data(self, dt):
        rows = []
        c0 = self.sc.cup
        for v0, col, size, delay in self.sparks:
            t = dt - delay
            if t <= 0:
                continue
            drag = 1.4
            e = math.exp(-drag * t)
            vt = T3.G / drag
            p = c0 + np.array([v0[0] * (1 - e) / drag, (v0[1] + vt) * (1 - e) / drag - vt * t, v0[2] * (1 - e) / drag])
            fade = max(0.0, 1.0 - t / 2.2)
            if p[1] < 0.02 or fade <= 0:
                continue
            rows.append(np.concatenate([p, col * fade, [size * 70]]))
        return np.array(rows, np.float32) if rows else None

    # --------------------------------------------------------------- drawing
    def _set(self, prog, **kw):
        for k, v in kw.items():
            if k in prog:
                if isinstance(v, np.ndarray) and v.ndim == 2:
                    prog[k].write(v.T.astype("f4").tobytes())
                else:
                    prog[k].value = tuple(v) if isinstance(v, np.ndarray) else v

    def render_hdr(self, s, eye, tgt, t_video, fx=True):
        sc, ctx = self.sc, self.ctx
        bp, brot, _ = sc.state(s)
        bang = sc.blade_angle(s)
        Mball = np.eye(4, dtype=np.float32)
        Mball[:3, 3] = bp
        # blade model: pivot above the track, swing around the track tangent
        piv = sc.blade_p + sc.blade_U * 1.38
        z = sc.blade_T / np.linalg.norm(sc.blade_T)
        yv = np.array([0, 1.0, 0])
        x = np.cross(yv, z)
        x /= np.linalg.norm(x)
        Rb = np.stack([x, yv, z], axis=1) @ rodrigues(np.array([0, 0, 1.0]), bang)
        Mbl = np.eye(4, dtype=np.float32)
        Mbl[:3, :3] = Rb
        Mbl[:3, 3] = piv
        objs = [("floor", np.eye(4), 1, 0.0, 0.3, 1.0), ("track", np.eye(4), 0, 0.85, 0.85, 1.0),
                ("ribs", np.eye(4), 0, 0.6, 0.6, 1.0), ("sup", np.eye(4), 0, 0.7, 0.5, 1.0),
                ("neon", np.eye(4), 0, 0.0, 0.9, 1.0), ("cup", np.eye(4), 0, 0.55, 0.9, 1.0),
                ("rim", np.eye(4), 3, 0.0, 0.9, 1.0), ("ball", Mball, 2, 1.0, 1.0, 1.0),
                ("blade", Mbl, 0, 0.6, 0.95, 1.0), ("blade_edge", Mbl, 0, 0.0, 0.9, 1.0)]
        # shadow pass
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        for name, M, *_ in objs:
            if name in ("floor", "neon", "rim", "blade_edge"):
                continue
            self._set(self.sprog, u_light=self.light, u_model=M.astype(np.float32))
            self.meshes[name][1].render()
        # main pass
        self.msfbo.use()
        self.msfbo.clear(0, 0, 0, 1, depth=1.0)
        ctx.disable(moderngl.DEPTH_TEST)
        self.quads["sky"].render(moderngl.TRIANGLE_STRIP)
        ctx.enable(moderngl.DEPTH_TEST)
        proj = perspective(FOVY, W / H, 0.05, 120)
        vp = proj @ look_at(eye, tgt)
        self.shadow_tex.use(0)
        glow = 0.6 + 0.4 * math.sin(t_video * 7)
        if fx and t_video >= self.v_land:
            glow = 1.0 + 2.5 * math.exp(-(t_video - self.v_land) * 2.5)
        self._set(self.prog, u_vp=vp, u_light=self.light, u_eye=np.array(eye, np.float32), u_sun=self.sun.astype(np.float32),
                  u_shadow=0, u_ballrot=brot.T.astype(np.float32), u_fog=np.array([0.10, 0.03, 0.14], np.float32),
                  u_time=t_video, u_cupglow=glow)
        for name, M, mode, metal, gloss, eg in objs:
            self._set(self.prog, u_model=np.asarray(M, np.float32), u_mode=mode, u_metal=metal, u_gloss=gloss, u_emit_gain=eg)
            self.meshes[name][0].render()
        if fx and t_video >= self.v_land:
            data = self._spark_data(t_video - self.v_land)
            if data is not None:
                self.pts_buf.write(data.tobytes())
                ctx.enable(moderngl.BLEND)
                ctx.blend_func = moderngl.ONE, moderngl.ONE
                ctx.depth_mask = False
                self._set(self.pprog, u_vp=vp, u_scale=float(H) / 1920 * 1.0)
                self.pts_vao.render(moderngl.POINTS, vertices=len(data))
                ctx.depth_mask = True
                ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(self.hdr_fbo, self.msfbo)

    def post(self, seed):
        ctx = self.ctx
        ctx.disable(moderngl.DEPTH_TEST)
        blooms = []
        src = self.hdr
        for (ts, fbs, div) in self.small:
            fbs[0].use()
            src.use(0)
            self._set(self.bright, u_tex=0)
            self.quads["bright"].render(moderngl.TRIANGLE_STRIP)
            for _ in range(2):
                for a, b, d in ((0, 1, (1.0 / (W // div), 0)), (1, 0, (0, 1.0 / (H // div)))):
                    fbs[b].use()
                    ts[a].use(0)
                    self._set(self.blur, u_tex=0, u_dir=d)
                    self.quads["blur"].render(moderngl.TRIANGLE_STRIP)
            blooms.append(ts[0])
        self.out_fbo.use()
        self.hdr.use(0)
        blooms[0].use(1)
        blooms[1].use(2)
        self._set(self.final, u_tex=0, u_bloom=1, u_bloom2=2, u_seed=float(seed % 97))
        self.quads["final"].render(moderngl.TRIANGLE_STRIP)
        ctx.enable(moderngl.DEPTH_TEST)
        data = np.frombuffer(self.out_fbo.read(components=4), np.uint8).reshape(H, W, 4)[::-1]
        return data

    def _overlay(self, rgba, t_video, show_title_alpha, land_dt):
        """Text in the TikTok safe zone (cairo on top of the GL image)."""
        bgra = np.ascontiguousarray(rgba[..., [2, 1, 0, 3]])
        if show_title_alpha <= 0.01 and land_dt is None:
            return bgra.tobytes()
        surf = cairo.ImageSurface.create_for_data(memoryview(bgra), cairo.FORMAT_ARGB32, W, H, W * 4)
        c = cairo.Context(surf)

        def text(txt, y, size, alpha, scale=1.0, col=(1, 1, 1)):
            c.save()
            c.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            c.set_font_size(size)
            ext = c.text_extents(txt)
            c.translate(540, y)
            c.scale(scale, scale)
            c.move_to(-ext.width / 2 - ext.x_bearing, ext.height / 2)
            c.text_path(txt)
            c.set_source_rgba(0, 0, 0, 0.7 * alpha)
            c.set_line_width(size * 0.16)
            c.set_line_join(cairo.LINE_JOIN_ROUND)
            c.stroke_preserve()
            c.set_source_rgba(*col, alpha)
            c.fill()
            c.restore()
        text(TITLE, 300, 58, show_title_alpha)
        if land_dt is not None:
            sc_ = 0.6 + 0.4 * ease_out(land_dt / 0.35)
            text("PERFECT!", 330, 96, min(1.0, land_dt / 0.15), sc_, (1.0, 0.85, 0.35))
        surf.flush()
        return bgra.tobytes()

    def frame(self, k):
        n_act = N_FRAMES - WHIP
        t_video = k / FPS
        if k < n_act:
            self.render_hdr(self.smap[k], self.cams[0][k], self.cams[1][k], t_video)
            img = self.post(k)
            title = 1.0 - ease((t_video - 2.3) / 0.5)
            land = (t_video - self.v_land) if t_video >= self.v_land else None
            return self._overlay(img, t_video, title, land)
        # whip pan back to the start with motion blur; world resets under the blur
        e0, g0 = self.cams[0][n_act - 1], self.cams[1][n_act - 1]
        e1, g1 = self.cams[0][0], self.cams[1][0]
        sub = 5
        acc = np.zeros((H, W, 4), np.float32)
        for j in range(sub):
            u = (k - n_act + (j + 0.5) / sub) / WHIP
            e = ease(u)
            mid_lift = np.array([0, 3.0, 0]) * math.sin(math.pi * e)
            eye = e0 + (e1 - e0) * e + mid_lift
            tgt = g0 + (g1 - g0) * e + mid_lift
            if u < 0.5:
                self.render_hdr(self.smap[n_act - 1] + (k - n_act) / FPS, eye, tgt, t_video)
            else:
                self.render_hdr(0.0, eye, tgt, 0.0, fx=False)
            acc += self.post(k * 7 + j)
        img = np.clip(acc / sub + 0.5, 0, 255).astype(np.uint8)
        u_end = (k - n_act + 1) / WHIP
        return self._overlay(img, t_video, ease((u_end - 0.5) / 0.5), None)


# ----------------------------------------------------------------------------- sound
def build_audio(rd: Renderer):
    sc = rd.sc
    mx = Mixer()
    rng = np.random.default_rng(9)
    n_act = N_FRAMES - WHIP
    vt = np.arange(N_FRAMES) / FPS
    s_end = rd.smap[n_act - 1]

    def v_of(s):
        return float(np.interp(s, rd.smap, vt))
    # rolling: band noise + low hum, level and brightness follow the real speed
    amp = np.zeros(N_FRAMES)
    hz = np.zeros(N_FRAMES)
    for f in range(n_act):
        s = rd.smap[f]
        k = int(np.clip(np.searchsorted(sc.rt, s), 0, len(sc.rt) - 1))
        v = np.linalg.norm(sc.rv[k])
        on = sc.ron[k] or (sc.rs[k] < 0 and abs(sc.rv[k][1]) < 0.05 and v > 0.05)
        amp[f] = (0.12 * min(1.3, v / 4.0) ** 0.9) if on else 0.0
        hz[f] = 45 + 14 * v
    t_s = np.arange(len(mx.buf)) / SR
    env = np.interp(t_s, vt, amp, right=0)
    f_s = np.interp(t_s, vt, hz, right=45)
    n = rng.standard_normal(len(mx.buf))
    band = np.convolve(n, np.ones(18) / 18, "same") - np.convolve(n, np.ones(160) / 160, "same")
    hum = np.sin(2 * np.pi * np.cumsum(f_s) / SR) * 0.35
    mx.buf += (band * 4.0 + hum) * env
    # rib clicks (every 0.5 units of track) -> rhythmic ASMR ticks that speed up with the ball
    for sv in np.arange(0.6, sc.tr["s"][-1] - 0.2, 0.5):
        s = float(np.interp(sv, sc.rs[sc.ron], sc.rt[sc.ron]))
        if s <= s_end:
            mx.put(tick(rng.uniform(2300, 2900), rng, bright=0.5), v_of(s), 0.10)
    # neon arches: shimmer
    li = [i for i, tg in enumerate(sc.tr["tags"]) if tg == "loop"]
    for s_mark, step in ((2.6, 0), (sc.tr["s"][li[0]] - 0.6, 2), (sc.tr["s"][-1] - 0.05, 7)):
        s = float(np.interp(s_mark, sc.rs[sc.ron], sc.rt[sc.ron]))
        mx.put(glass_tick(major_hz(step, 79), rng), v_of(s), 0.25)
        mx.put(whoosh(0.35, 600, 4000, rng), v_of(s) - 0.12, 0.18)
    # loop: big swoosh
    mx.put(whoosh(1.4, 200, 2500, rng), v_of(sc.t_loop), 0.4)
    # blade: a whoosh at every pass through the bottom, the near miss loud + metallic shing
    for j in range(-6, 12):
        s = sc.blade_phase + j * math.pi / 2.4
        if 0 <= s <= s_end:
            near = abs(s - sc.blade_phase) < 0.01
            mx.put(whoosh(0.4, 300, 3500, rng), v_of(s) - 0.2, 0.6 if near else 0.08)
            if near:
                tt = np.arange(int(0.9 * SR)) / SR
                shing = sum(np.sin(2 * np.pi * f0 * tt) * np.exp(-tt * d) for f0, d in ((2900, 5), (4100, 7), (5600, 9)))
                mx.put(shing * np.minimum(1, tt / 0.01), v_of(s) - 0.05, 0.12)
    # launch: whoosh, slow-mo drop, riser cut at the landing
    t0 = v_of(sc.t_launch)
    mx.put(whoosh(0.6, 300, 3000, rng), t0 - 0.2, 0.45)
    tt = np.arange(int(1.6 * SR)) / SR
    drop = np.sin(2 * np.pi * (70 * tt - 18 * tt ** 2)) * np.exp(-tt * 1.6) * np.minimum(1, tt / 0.05)
    mx.put(drop, t0 - 0.05, 0.4)
    dur = max(0.3, rd.v_land - t0)
    tt = np.arange(int(dur * SR)) / SR
    f = 160 + 560 * (tt / dur) ** 2
    rise = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.5 + np.sin(2 * np.pi * np.cumsum(f * 1.5) / SR) * 0.25
    nz = rng.standard_normal(len(tt))
    nz = np.convolve(nz, np.ones(6) / 6, "same") - np.convolve(nz, np.ones(60) / 60, "same")
    envr = (tt / dur) ** 1.6 * np.minimum(1, (dur - tt) / 0.01)
    mx.put((rise + nz * 0.8) * envr, t0, 0.3)
    # cup collisions (real events) + celebration
    first = True
    for (s, kind, mag) in sc.run["events"]:
        if not kind.startswith("cup") or s > s_end:
            continue
        g = min(1.0, float(mag) / 4.0)
        mx.put(thunk(95 if kind == "cup_floor" else 150, 0.4, rng), v_of(s), 0.25 + 0.5 * g)
        mx.put(glass_tick(rng.uniform(1500, 2100), rng), v_of(s), 0.2 * g)
        if first:
            first = False
            for j, step in enumerate((0, 2, 4, 7, 9, 11, 14)):
                mx.put(bell(major_hz(step, 72), 2.4), v_of(s) + 0.06 * j, 0.2)
            for j in range(30):
                mx.put(tick(rng.uniform(3000, 5500), rng, bright=0.4), v_of(s) + rng.uniform(0.05, 1.3), 0.06)
    # whip pan
    mx.put(whoosh(WHIP / FPS + 0.15, 400, 5000, rng), (n_act - 4) / FPS, 0.5)
    pk = np.percentile(np.abs(mx.buf), 99.95) or 1.0
    mx.buf = np.tanh(mx.buf / pk * 1.1)
    return mx
