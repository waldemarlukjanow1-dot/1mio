"""Format 6 renderer - "Pendulum Wave": glowing glass orbs on V-strings under a brass rail, dark studio,
glossy floor with a real planar reflection, one warm spotlight from above (shadow map), a thin light gate on
the floor under the rail. Every centre crossing flashes the orb and plays its note.

The camera drifts on a closed path (all moves are whole-cycle sinusoids) -> frame N == frame 0, perfect loop.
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

from butterfly.parkour.render3d import (FS_BLUR, FS_BRIGHT, FS_FINAL, FS_SHADOW, VS_QUAD, VS_SHADOW, MeshData,
                                        cylinder, look_at, ortho, perspective, sphere)
from butterfly.pendulum.wave import Wave
from butterfly.satisfy.common import FPS, H, SR, W, Mixer, bell, mallet

SHADOW_RES = 2048
BG = (0.012, 0.016, 0.035)
BRASS = (0.30, 0.20, 0.10)
WOOD = (0.16, 0.09, 0.05)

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
uniform vec3 u_eye; uniform vec3 u_L; uniform vec3 u_lcol; uniform sampler2DShadow u_shadow; uniform float u_texel;
uniform int u_mode; uniform float u_gloss; uniform vec3 u_col; uniform float u_glow; uniform float u_refl;
uniform vec3 u_bg;
in vec3 v_pos; in vec3 v_norm; in vec3 v_col; in float v_emit; in vec4 v_ls; in vec3 v_obj;
out vec4 f_col;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y);
}
float shadow(){
  if (u_refl > 0.5) return 1.0;
  vec3 p = v_ls.xyz / v_ls.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
  float s = 0.0;
  for (int i=-2;i<=2;i++) for (int j=-2;j<=2;j++)
    s += texture(u_shadow, vec3(p.xy + vec2(i,j) * u_texel * 1.2, p.z - 0.0012));
  return s / 25.0;
}
// spotlight cone straight above the apparatus
float spot(vec3 p){ vec2 q = (p.xz - vec2(-0.05, 0.0)) / vec2(1.0, 1.35); return exp(-dot(q, q) / 1.3) * 0.9 + 0.1; }
vec3 env(vec3 r){
  vec3 c = mix(vec3(0.02,0.025,0.05), vec3(0.10,0.11,0.16), smoothstep(-0.3, 0.6, r.y));
  c += vec3(1.4,1.2,0.95) * smoothstep(0.93, 0.99, dot(r, normalize(u_L)));
  c += vec3(0.35,0.42,0.6) * smoothstep(0.85, 0.99, dot(r, normalize(vec3(-0.9, 0.35, -0.3)))) ;   // cool rim softbox
  return c;
}
void main(){
  vec3 N = normalize(v_norm); vec3 V = normalize(u_eye - v_pos); vec3 L = normalize(u_L);
  float sh = shadow();
  float sp = spot(v_pos);
  float ndl = max(dot(N, L), 0.0);
  vec3 amb = mix(vec3(0.020,0.024,0.040), vec3(0.06,0.065,0.09), N.y * 0.5 + 0.5);
  vec3 col; float alpha = 1.0;
  if (u_mode == 1) {                                     // glossy dark floor (blended over the reflection)
    float n = noise(v_pos.xz * 3.0) * 0.6 + noise(v_pos.xz * 17.0) * 0.4;
    vec3 base = vec3(0.017, 0.020, 0.034) * (0.85 + 0.25 * n);
    col = base * (u_lcol * ndl * sh * sp * 1.6 + amb * 2.0);
    vec3 H = normalize(L + V);
    col += u_lcol * pow(max(dot(N, H), 0.0), 60.0) * 0.18 * sh * sp;
    float fres = 0.08 + 0.92 * pow(1.0 - max(dot(N, V), 0.0), 4.0);
    alpha = mix(0.80, 0.55, fres);
    if (u_glow < -0.5) alpha = 1.0;                        // more mirror at grazing angles
    float d = length(v_pos.xz);
    float fog = smoothstep(2.2, 7.5, d);
    col = mix(col, u_bg, fog); alpha = mix(alpha, 1.0, fog);
  } else if (u_mode == 2) {                              // glowing glass orb
    float nv = max(dot(N, V), 0.0);
    float fres = 0.04 + 0.96 * pow(1.0 - nv, 5.0);
    vec3 core = u_col * u_col;
    float inner = pow(nv, 1.6);
    vec3 body = core * (0.30 + 0.9 * inner) * (0.55 + 0.45 * ndl * sh) + core * inner * (0.55 + 2.6 * u_glow);
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(N, H), 0.0), 260.0) * 3.0 * sh;
    col = body * (1.0 - fres * 0.6) + env(reflect(-V, N)) * fres * 0.9 + u_lcol * spec;
  } else if (u_mode == 3) {                              // string (thin, catches light)
    col = vec3(0.75, 0.76, 0.8) * (u_lcol * (0.25 + 0.75 * abs(dot(N, L))) * sp * 0.55 + amb * 3.0);
  } else if (u_mode == 4) {                              // light gate line on the floor
    col = v_col * v_emit;
  } else {                                               // brass / wood
    vec3 base = v_col;
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(N, H), 0.0), mix(10.0, 120.0, u_gloss)) * u_gloss * sh;
    col = base * (u_lcol * ndl * sh * sp + amb * 1.5) + u_lcol * base * spec * 1.6
        + env(reflect(-V, N)) * base * 0.35 * u_gloss;
  }
  if (u_refl > 0.5) {                                    // mirrored copy under the floor: darker + bluish
    col *= vec3(0.55, 0.58, 0.68);
  }
  f_col = vec4(col, alpha);
}"""

VS_PTS = """
#version 330
uniform mat4 u_vp; uniform float u_scale;
in vec3 in_pos; in vec3 in_col; in float in_size;
out vec3 v_col;
void main(){ vec4 p = u_vp * vec4(in_pos, 1.0); gl_Position = p; gl_PointSize = max(1.0, u_scale * in_size / p.w); v_col = in_col; }"""
FS_PTS = """
#version 330
in vec3 v_col; out vec4 f_col;
void main(){ vec2 d = gl_PointCoord - 0.5; float a = exp(-dot(d,d) * 16.0); f_col = vec4(v_col * a, 1.0); }"""

FS_FINAL_P = FS_FINAL.replace("texture(u_bloom, uv).rgb * 0.55 + texture(u_bloom2, uv).rgb * 0.45",
                              "texture(u_bloom, uv).rgb * 0.50 + texture(u_bloom2, uv).rgb * 0.55")
FS_FINAL_P = FS_FINAL_P.replace("c *= 1.0 - 0.45 * smoothstep(0.35, 0.85, length(d * vec2(1.0, 0.75)));",
                                "c *= 1.0 - 0.35 * smoothstep(0.40, 0.95, length(d * vec2(1.0, 0.75)));")
assert "bloom2, uv).rgb * 0.55" in FS_FINAL_P


def quad_y(md, x0, x1, z0, z1, y, col=(1, 1, 1), emit=0.0):
    from butterfly.parkour.render3d import _vert
    n = (0, 1, 0)
    v = [_vert((x0, y, z0), n, col, emit), _vert((x1, y, z0), n, col, emit),
         _vert((x0, y, z1), n, col, emit), _vert((x1, y, z1), n, col, emit)]
    md.add(v, [0, 2, 1, 1, 2, 3])


def boxm(md, lo, hi, col):
    from butterfly.parkour.render3d import _vert
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    c = (lo + hi) / 2
    h = (hi - lo) / 2
    for ax in range(3):
        for s in (-1, 1):
            n = np.zeros(3)
            n[ax] = s
            a1, a2 = [i for i in range(3) if i != ax]
            vs = []
            for u, w in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                p = c.copy()
                p[ax] += s * h[ax]
                p[a1] += u * h[a1]
                p[a2] += w * h[a2]
                vs.append(_vert(p, n, col, 0.0))
            md.add(vs, [0, 1, 2, 1, 3, 2])


def seg_model(p0, p1, r):
    """unit cylinder (y in 0..1, radius 1) -> segment p0..p1 with radius r."""
    d = np.asarray(p1, float) - np.asarray(p0, float)
    L = np.linalg.norm(d)
    y = d / L
    a = np.cross(y, [0, 0, 1.0])
    if np.linalg.norm(a) < 1e-6:
        a = np.cross(y, [1.0, 0, 0])
    a /= np.linalg.norm(a)
    b = np.cross(a, y)
    M = np.eye(4, dtype=np.float32)
    M[:3, 0] = a * r
    M[:3, 1] = y * L
    M[:3, 2] = b * r
    M[:3, 3] = p0
    return M


class PendulumFilm:
    def __init__(self, wave: Wave, cfg: dict):
        self.wave, self.cfg = wave, cfg
        self.T = wave.T
        self.n_frames = int(round(self.T * FPS))
        cam = cfg["camera"]
        self.cam = cam
        self.fovy = cam["fovy"]
        self.L = np.array(cfg["light_dir"], float)
        self.L /= np.linalg.norm(self.L)
        self.lcol = np.array([1.0, 0.88, 0.72]) * 2.1
        self.events = wave.gate_events(-3.0, self.T + 3.0)
        self.ev_by_k = {}
        for t, k in self.events:
            self.ev_by_k.setdefault(k, []).append(t)
        self._gl()
        self._meshes()

    # ------------------------------------------------------------------ GL
    def _gl(self):
        ctx = self.ctx = moderngl.create_standalone_context(backend="egl")
        ctx.enable(moderngl.DEPTH_TEST | moderngl.PROGRAM_POINT_SIZE)
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.sprog = ctx.program(vertex_shader=VS_SHADOW, fragment_shader=FS_SHADOW)
        self.pprog = ctx.program(vertex_shader=VS_PTS, fragment_shader=FS_PTS)
        self.bright = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BRIGHT)
        self.blur = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BLUR)
        self.final = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_FINAL_P)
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
        self.pts_buf = ctx.buffer(reserve=4 * 7 * 8000)
        self.pts_vao = ctx.vertex_array(self.pprog, [(self.pts_buf, "3f 3f 1f", "in_pos", "in_col", "in_size")])

    def _upload(self, md):
        v, i = md.arrays()
        vbo = self.ctx.buffer(v.tobytes())
        ibo = self.ctx.buffer(i.tobytes())
        vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 3f 1f", "in_pos", "in_norm", "in_col", "in_emit")], ibo)
        svao = self.ctx.vertex_array(self.sprog, [(vbo, "3f 28x", "in_pos")], ibo)
        return vao, svao

    def _meshes(self):
        wv = self.wave
        Y0 = wv.Y0
        zmax = wv.pends[0].z + 0.16
        zmin = wv.pends[-1].z - 0.16
        px = -0.62                                   # posts stand behind the swing plane (never block the view)
        frame = MeshData()
        wood = MeshData()
        for z in (zmin, zmax):
            cylinder(frame, (px, 0.06, z), (px, Y0 + 0.05, z), 0.022, BRASS, n=20)
            cylinder(frame, (px, Y0 + 0.05, z), (0.04, Y0 + 0.05, z), 0.016, BRASS, n=16)
            cylinder(frame, (0.0, Y0 + 0.05, z), (0.0, Y0 - 0.005, z), 0.014, BRASS, n=16)
            sphere(frame, 0.03, BRASS, nu=20, nv=12)
            v, i = frame.v[-1], frame.i[-1]
            v[:, 0:3] += np.array([px, Y0 + 0.05, z], np.float32)
        cylinder(frame, (0.0, Y0, zmin - 0.04), (0.0, Y0, zmax + 0.04), 0.011, BRASS, n=24)   # the rail
        for p in wv.pends:                                    # anchor rings
            for s in (-1, 1):
                za = p.z + s * self.cfg["bifilar"]
                cylinder(frame, (0, Y0 - 0.019, za - 0.006), (0, Y0 - 0.019, za + 0.006), 0.009, BRASS, n=10)
        for z in (zmin, zmax):
            cylinder(wood, (px, 0.0, z), (px, 0.06, z), 0.09, WOOD, n=28)
            quad_y(wood, px - 0.09, px + 0.09, z - 0.09, z + 0.09, 0.06, col=WOOD)
        self.frame_m = self._upload(frame)
        self.wood_m = self._upload(wood)
        floor = MeshData()
        quad_y(floor, -12, 12, -12, 12, 0.0)
        self.floor_m = self._upload(floor)
        gate = MeshData()
        quad_y(gate, -0.006, 0.006, zmin + 0.04, zmax - 0.04, 0.0015, col=(1.0, 0.75, 0.45), emit=0.9)
        self.gate_m = self._upload(gate)
        orb = MeshData()
        sphere(orb, 1.0, (1, 1, 1), nu=48, nv=32)
        self.orb_m = self._upload(orb)
        cap = MeshData()
        cylinder(cap, (0, 0.80, 0), (0, 1.12, 0), 0.22, BRASS, n=16)   # little brass cap on top of each orb
        self.cap_m = self._upload(cap)
        cyl = MeshData()
        cylinder(cyl, (0, 0, 0), (0, 1, 0), 1.0, (1, 1, 1), n=8)
        self.cyl_m = self._upload(cyl)

    # ------------------------------------------------------------------ state
    def camera(self, t):
        c = self.cam
        u = 2 * math.pi * t / self.T
        yaw = math.radians(c["yaw"] + c["yaw_amp"] * math.sin(u))
        pitch = math.radians(c["pitch"] + c["pitch_amp"] * 0.5 * (1 - math.cos(u)))
        dist = c["dist"] + c["dist_amp"] * 0.5 * (1 - math.cos(u)) + 0.08 * math.sin(2 * u)
        tgt = np.array(c["target"], float) + np.array([0.0, 0.05 * math.sin(u), 0.0])
        d = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
        return tgt + d * dist, tgt

    def glow(self, k, t):
        g = 0.0
        for tc in self.ev_by_k.get(k, []):
            dt = t - tc
            if 0 <= dt < 1.2:
                g = max(g, math.exp(-dt * 4.5))
            elif -0.03 < dt < 0:
                g = max(g, 1 + dt / 0.03)
        return g

    def bobs(self, t):
        s = self.wave.sim_time(t)
        out = []
        for p in self.wave.pends:
            pos, th = self.wave.bob(p, s)
            out.append((p, pos, th))
        return out

    def _set(self, prog, **kw):
        for k, v in kw.items():
            if k in prog:
                if isinstance(v, np.ndarray) and v.ndim == 2:
                    prog[k].write(v.T.astype("f4").tobytes())
                else:
                    prog[k].value = tuple(float(x) for x in v) if isinstance(v, np.ndarray) else v

    def _draw_dynamic(self, prog, bobs, t, refl, shadow=False):
        R = self.wave.R
        Y0 = self.wave.Y0
        b = self.cfg["bifilar"]
        S = np.diag([1, -1, 1, 1]).astype(np.float32) if refl else np.eye(4, dtype=np.float32)
        key = "u_light" if shadow else None
        for p, pos, th in bobs:
            c, s = math.cos(th), math.sin(th)
            rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], np.float32)
            M = np.eye(4, dtype=np.float32)
            M[:3, :3] = rot * R
            M[:3, 3] = pos
            top = pos + rot @ np.array([0, R * 1.08, 0])
            segs = [seg_model((0, Y0 - 0.019, p.z + sg * b), top, 0.0016) for sg in (-1, 1)]
            if shadow:
                for Ms in segs:
                    self._set(prog, u_model=Ms)
                    self.cyl_m[1].render()
                self._set(prog, u_model=M)
                self.orb_m[1].render()
                continue
            self._set(prog, u_mode=3, u_gloss=0.0)
            for Ms in segs:
                self._set(prog, u_model=S @ Ms)
                self.cyl_m[0].render()
            self._set(prog, u_model=S @ M, u_mode=0, u_gloss=0.9)
            self.cap_m[0].render()
            self._set(prog, u_model=S @ M, u_mode=2, u_col=np.array(p.col, np.float32),
                      u_glow=float(self.glow(p.k, t)))
            self.orb_m[0].render()

    def points(self, t, bobs):
        pts = []
        # light trails: where every orb was during the last 0.32 s
        n = 22
        s = self.wave.sim_time(t)
        for p, pos, th in bobs:
            ts = s - np.linspace(0.012, 0.24, n)
            ths = p.theta(ts)
            P = np.column_stack([p.L * np.sin(ths), self.wave.Y0 - p.L * np.cos(ths), np.full(n, p.z)])
            fade = (1 - np.linspace(0, 1, n)) ** 1.6
            g = 0.25 + 0.6 * self.glow(p.k, t)
            col = np.array(p.col)[None, :] ** 2 * (fade * g)[:, None] * 0.55
            size = self.wave.R * (1.1 - 0.75 * np.linspace(0, 1, n))
            pts.append(np.column_stack([P, col, size]))
            # gate flash on the floor under the rail
            gl = self.glow(p.k, t)
            if gl > 0.01:
                pts.append(np.array([[0.0, 0.004, p.z, *(np.array(p.col) * 2.2 * gl), 0.20]]))
        return np.vstack(pts).astype(np.float32)

    # ------------------------------------------------------------------ frame
    def render(self, t):
        ctx = self.ctx
        eye, tgt = self.camera(t)
        bobs = self.bobs(t)
        I = np.eye(4, dtype=np.float32)
        S = np.diag([1, -1, 1, 1]).astype(np.float32)
        # shadow pass (light from above)
        ext = 1.9
        ctr = np.array([-0.2, 0.9, 0.0])
        lv = look_at(ctr + self.L * 8, ctr, (0, 0, -1) if abs(self.L[1]) > 0.9 else (0, 1, 0))
        light = ortho(-ext, ext, -ext, ext, 1, 16) @ lv
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        self._set(self.sprog, u_light=light, u_model=I)
        self.frame_m[1].render()
        self.wood_m[1].render()
        self._draw_dynamic(self.sprog, bobs, t, False, shadow=True)
        # main pass
        self.msfbo.use()
        self.msfbo.clear(*BG, 1.0, depth=1.0)
        vp = perspective(self.fovy, W / H, 0.05, 40) @ look_at(eye, tgt, (0, 1, 0))
        self.shadow_tex.use(0)
        self._set(self.prog, u_vp=vp, u_light=light, u_eye=eye.astype(np.float32), u_L=self.L.astype(np.float32),
                  u_lcol=self.lcol.astype(np.float32), u_shadow=0, u_texel=1.0 / SHADOW_RES,
                  u_bg=np.array(BG, np.float32), u_glow=0.0)
        # 1) mirrored world under the floor
        if self.cfg.get("reflection", False):
            self._set(self.prog, u_refl=1.0)
            self._set(self.prog, u_model=S, u_mode=0, u_gloss=0.85)
            self.frame_m[0].render()
            self._set(self.prog, u_gloss=0.15)
            self.wood_m[0].render()
            self._draw_dynamic(self.prog, bobs, t, True)
        # 2) the floor blended over it
        self._set(self.prog, u_refl=0.0)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self._set(self.prog, u_model=I, u_mode=1, u_gloss=0.0, u_glow=0.0 if self.cfg.get("reflection", False) else -1.0)
        self.floor_m[0].render()
        ctx.disable(moderngl.BLEND)
        self._set(self.prog, u_mode=4, u_glow=0.0)
        self.gate_m[0].render()
        # 3) the real world
        self._set(self.prog, u_model=I, u_mode=0, u_gloss=0.85)
        self.frame_m[0].render()
        self._set(self.prog, u_gloss=0.15)
        self.wood_m[0].render()
        self._draw_dynamic(self.prog, bobs, t, False)
        # 4) additive light trails + gate flashes
        data = self.points(t, bobs)
        self.pts_buf.write(data.tobytes())
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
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
        img = self.render(k / FPS)
        return np.ascontiguousarray(img[..., [2, 1, 0, 3]]).tobytes()

    # ------------------------------------------------------------------ QA helper
    def project(self, t, p):
        eye, tgt = self.camera(t)
        vp = perspective(self.fovy, W / H, 0.05, 40) @ look_at(eye, tgt, (0, 1, 0))
        q = vp @ np.array([*p, 1.0])
        q = q[:3] / q[3]
        return (q[0] * 0.5 + 0.5) * W, (1 - (q[1] * 0.5 + 0.5)) * H

    def safe_zone_report(self, step=6):
        bad, xs, ys = 0, [], []
        for k in range(0, self.n_frames, step):
            t = k / FPS
            for p, pos, th in self.bobs(t):
                x, y = self.project(t, pos)
                xs.append(x)
                ys.append(y)
                if not (140 <= x <= 940 and 160 <= y <= 1500):
                    bad += 1
        return {"orb_x": [round(min(xs)), round(max(xs))], "orb_y": [round(min(ys)), round(max(ys))],
                "outside_samples": bad}


# ----------------------------------------------------------------------------- audio
def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def pad(freqs, dur):
    t = np.arange(int(dur * SR)) / SR
    s = np.zeros_like(t)
    for f in freqs:
        for det in (-0.6, 0.6):
            s += np.sin(2 * np.pi * (f + det) * t + det) * 0.5
    env = np.minimum(1, t / 1.6) * np.minimum(1, (dur - t) / 1.8)
    return s * np.clip(env, 0, 1)


def build_audio(fm: PendulumFilm):
    """Notes = the orbs. Only a quiet pad underneath (all synthesised, no samples)."""
    mixer = Mixer(seconds=fm.T + 5)
    for t, k in fm.events:
        p = fm.wave.pends[k]
        f = hz(p.note)
        tt = t % fm.T
        g = 0.30 * (1.0 - 0.35 * k / len(fm.wave.pends))       # high notes a bit softer
        mixer.put(mallet(f, 1.6, bright=0.45), tt, g)
        mixer.put(bell(f, 2.2), tt, g * 0.22)
    # slow chord pad: Cmaj9 -> Am7 -> Fmaj7 -> G6, eight chords per cycle, seamless (mixer wraps the tail)
    chords = [(48, 55, 64, 71, 74), (45, 52, 60, 67, 71), (41, 48, 57, 64, 67), (43, 50, 59, 64, 69)]
    n = 8
    seg = fm.T / n
    for i in range(n):
        ch = chords[i % 4]
        mixer.put(pad([hz(m) for m in ch], seg + 2.0), i * seg - 0.0, 0.020)
    mixer.peak = 0.80
    return mixer


def encode(fm: PendulumFilm, mixer: Mixer, out_path, frames=None):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = fm.n_frames if frames is None else frames
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        wav = os.path.join(tmp, "a.wav")
        mixer.write(wav, length=fm.T, wrap=True, peak=mixer.peak)
        tmpv = os.path.join(tmp, "v.mp4")
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
               "-profile:v", "high", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k",
               "-t", f"{n / FPS:.3f}", tmpv]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(n):
            p.stdin.write(fm.frame(i))
        p.stdin.close()
        err = p.stderr.read().decode(errors="replace")
        if p.wait() != 0:
            raise RuntimeError(err)
        os.replace(tmpv, out_path)
    return out_path
