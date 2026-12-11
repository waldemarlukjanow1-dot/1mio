"""Format 6 - "Pendulum Wave": exact physics of a pendulum-wave apparatus.

N pendulums hang from one rail. Pendulum k makes exactly (n0 + k) full swings in the cycle time T, so after T
all of them are back in one line -> the video is a perfect loop without any trick.

Real physics, no small-angle shortcut:
  * every bob is released with the same horizontal displacement d (a straight release board)
    -> short pendulums start at a much larger angle than long ones
  * the large-angle period is T_k = 4 K(m) / w0,  m = sin^2(theta0/2),  w0 = sqrt(g/L)   (complete elliptic integral)
  * the length L_k is solved so that this *exact* period is T / (n0 + k)
  * the motion is the closed-form solution theta(t) = 2 asin( sqrt(m) * cd(w0 t | m) )  (Jacobi elliptic functions)
  * centre crossings (light gate) are analytic: theta = 0 at t = T_k (j + 1/4) (moving -x) and T_k (j + 3/4) (+x)
verify() integrates the ODE  theta'' = -(g/L) sin(theta)  independently with RK4 and compares.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.special import ellipj, ellipk

DEFAULT = {
    "seed": 6,
    "cycle": 42.0,            # seconds until all pendulums line up again (= video length)
    "n": 16,                  # pendulums
    "n0": 16,                 # swings of the longest pendulum per cycle
    "g": 9.81,
    "release": 0.26,          # horizontal release displacement [m]
    "spacing": 0.095,          # distance between pendulums along the rail [m]
    "bob_r": 0.045,
    "floor_gap": 0.13,        # lowest point of the longest bob above the floor
    "bifilar": 0.055,         # half distance of the two string anchors (V-suspension keeps the swing plane)
    "notes": [55, 57, 60, 62, 64, 67, 69, 72, 74, 76, 79, 81, 84, 86, 88, 91],   # G3 .. G6, C-major pentatonic
    "gate_dir": -1,           # which crossing direction sounds the note (-1: moving to -x)
    "start": -1.25,           # video t=0 is this far before the perfect line-up (hook: they converge first)
    "camera": {"fovy": 31.0, "dist": 5.1, "yaw": 0.0, "yaw_amp": 10.0, "pitch": 70.0, "pitch_amp": 17.0,
               "dist_amp": -0.2, "target": [0.0, 0.75, 0.06]},
    "reflection": False,
    "light_dir": [0.38, 1.0, 0.52],
    "hue0": 0.0, "hue1": 0.80,
}


def load_config(path=None):
    cfg = json.loads(json.dumps(DEFAULT))
    if path:
        user = json.loads(Path(path).read_text())
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def period(L, d, g):
    th0 = math.asin(min(0.999, d / L))
    m = math.sin(th0 / 2) ** 2
    return 4 * ellipk(m) / math.sqrt(g / L), th0, m


def solve_length(P, d, g):
    """Length whose exact large-angle period (released at displacement d) is P."""
    L = g * (P / (2 * math.pi)) ** 2
    for _ in range(200):
        _, th0, m = period(L, d, g)
        L_new = g * (P / (4 * ellipk(m))) ** 2
        if abs(L_new - L) < 1e-13:
            break
        L = L_new
    return L


@dataclass
class Pendulum:
    k: int
    L: float
    P: float
    th0: float
    m: float
    w0: float
    z: float
    note: int
    col: tuple = field(default=(1, 1, 1))

    def theta(self, t):
        t = np.asarray(t, float)
        sn, cn, dn, _ = ellipj(self.w0 * t, self.m)
        return 2 * np.arcsin(np.clip(math.sqrt(self.m) * cn / dn, -1, 1))

    def crossings(self, t0, t1, direction):
        """analytic light-gate times in [t0, t1)."""
        off = 0.25 if direction < 0 else 0.75
        j0 = math.floor(t0 / self.P - off) - 1
        out = []
        for j in range(j0, j0 + int((t1 - t0) / self.P) + 4):
            tc = (j + off) * self.P
            if t0 <= tc < t1:
                out.append(tc)
        return out


class Wave:
    def __init__(self, cfg):
        self.cfg = cfg
        g, d, T = cfg["g"], cfg["release"], cfg["cycle"]
        n = cfg["n"]
        self.T, self.g, self.d = T, g, d
        import colorsys
        self.pends = []
        for k in range(n):
            P = T / (cfg["n0"] + k)
            L = solve_length(P, d, g)
            Pk, th0, m = period(L, d, g)
            h = cfg["hue0"] + (cfg["hue1"] - cfg["hue0"]) * k / max(1, n - 1)
            col = colorsys.hsv_to_rgb(h % 1.0, 0.78, 1.0)
            z = ((n - 1) / 2 - k) * cfg["spacing"]          # k=0 (longest, lowest note) at +z = near the camera
            self.pends.append(Pendulum(k, L, Pk, th0, m, math.sqrt(g / L), z, cfg["notes"][k % len(cfg["notes"])], col))
        self.R = cfg["bob_r"]
        self.Y0 = self.pends[0].L + cfg["floor_gap"] + self.R    # rail height

    def sim_time(self, t_video):
        return t_video + self.cfg["start"]

    def bob(self, p: Pendulum, s):
        th = p.theta(s)
        return np.array([p.L * math.sin(th), self.Y0 - p.L * math.cos(th), p.z]), float(th)

    def gate_events(self, t_video0, t_video1):
        """(video time, pendulum index) of every sounding light-gate crossing."""
        ev = []
        s0 = self.sim_time(t_video0)
        for p in self.pends:
            for tc in p.crossings(s0, s0 + (t_video1 - t_video0), self.cfg["gate_dir"]):
                ev.append((tc - s0 + t_video0, p.k))
        return sorted(ev)

    def table(self):
        return [dict(k=p.k, L=round(p.L, 5), swings=self.cfg["n0"] + p.k, period=round(p.P, 6),
                     angle_deg=round(math.degrees(p.th0), 2), note=p.note) for p in self.pends]


def verify(wave: Wave, dt=2e-4):
    """Independent check: RK4 on theta'' = -(g/L) sin(theta) for one full cycle."""
    T = wave.T
    n = int(round(T / dt))
    worst_track, worst_loop, worst_gate, worst_energy = 0.0, 0.0, 0.0, 0.0
    for p in wave.pends:
        a = -wave.g / p.L
        th, om = p.th0, 0.0
        E0 = 0.5 * p.L ** 2 * om ** 2 + wave.g * p.L * (1 - math.cos(th))
        ts = np.arange(0, n + 1) * dt
        ref = p.theta(ts)
        prev = th
        gates = p.crossings(0.0, T, -1) + p.crossings(0.0, T, +1)
        found = []

        def f(x, w):
            return w, a * math.sin(x)
        for i in range(n):
            k1 = f(th, om)
            k2 = f(th + dt / 2 * k1[0], om + dt / 2 * k1[1])
            k3 = f(th + dt / 2 * k2[0], om + dt / 2 * k2[1])
            k4 = f(th + dt * k3[0], om + dt * k3[1])
            th_n = th + dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
            om = om + dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
            if (prev > 0) != (th_n > 0):
                found.append(i * dt + dt * prev / (prev - th_n))
            prev = th = th_n
            if i % 50 == 0:
                worst_track = max(worst_track, abs(th - ref[i + 1]) * p.L)
        E = 0.5 * p.L ** 2 * om ** 2 + wave.g * p.L * (1 - math.cos(th))
        worst_energy = max(worst_energy, abs(E - E0) / E0)
        worst_loop = max(worst_loop, abs(math.sin(th) - math.sin(p.th0)) * p.L)
        gates = sorted(gates)
        if len(gates) == len(found):
            worst_gate = max(worst_gate, max(abs(x - y) for x, y in zip(gates, found)))
        else:
            worst_gate = float("inf")
    return {"pendulums": len(wave.pends), "track_err_mm": worst_track * 1000, "loop_err_mm": worst_loop * 1000,
            "gate_err_ms": worst_gate * 1000, "energy_drift": worst_energy}
