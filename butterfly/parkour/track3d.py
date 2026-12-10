"""3D parkour track + ball physics for "NEON RAIL RUN".

Units: 1 unit = 2.5 m (big heavy ball on a giant track) -> g = 3.92 units/s^2, ball radius 0.12.
The track is built with a 3D turtle (C1-smooth: drop, banked helix turn, vertical loop, straight with
a swinging blade, kicker). The ball rolls without slipping: a = 5/7 * g * slope - rolling resistance -
air drag; contact (normal force > 0) is checked everywhere, including the loop top. After the kicker
it flies ballistically into a cup that is placed exactly where the real trajectory crosses the rim.
"""
from __future__ import annotations

import math

import numpy as np

G = 3.92
BALL_R = 0.12
DS = 0.01
SIM_DT = 1.0 / 960.0


def _rot(v, axis, ang):
    """Rodrigues rotation of v around unit axis."""
    axis = axis / np.linalg.norm(axis)
    c, s = math.cos(ang), math.sin(ang)
    return v * c + np.cross(axis, v) * s + axis * np.dot(axis, v) * (1 - c)


SECTIONS = [
    ("pitch", {"r": 1.0, "ang": -42}),
    ("straight", {"len": 3.2}),
    ("pitch", {"r": 2.4, "ang": 42}),
    ("yaw", {"r": 3.6, "ang": 180, "drop": 1.0}),
    ("straight", {"len": 1.2}),
    ("loop", {"r": 0.95, "shift": 0.55}),
    ("straight", {"len": 2.2, "tag": "blade"}),
    ("yaw", {"r": 3.4, "ang": -80, "drop": 0.5}),
    ("straight", {"len": 0.5}),
    ("pitch", {"r": 1.6, "ang": 26, "tag": "kicker"}),
]
START = np.array([0.0, 7.4, 0.0])


def _build_raw(sections=SECTIONS, bank=None):
    p = START.copy()
    F = np.array([1.0, 0.0, 0.0])
    U = np.array([0.0, 1.0, 0.0])
    pts, ups, banks, tags = [p.copy()], [U.copy()], [0.0], [""]
    for kind, a in sections:
        tag = a.get("tag", "")
        if kind == "straight":
            n = int(a["len"] / DS)
            for _ in range(n):
                p = p + F * DS
                pts.append(p.copy()); ups.append(U.copy()); banks.append(0.0); tags.append(tag)
        elif kind == "pitch":
            ang = math.radians(a["ang"])
            n = int(abs(ang) * a["r"] / DS)
            R = np.cross(F, U)
            d = ang / n
            for _ in range(n):
                p = p + F * DS
                F = _rot(F, R, d)
                U = _rot(U, R, d)
                pts.append(p.copy()); ups.append(U.copy()); banks.append(0.0); tags.append(tag)
        elif kind == "yaw":
            ang = math.radians(a["ang"])
            n = int(abs(ang) * a["r"] / DS)
            d = ang / n
            drop = a.get("drop", 0.0) / n
            for k in range(n):
                w = 2.0 * math.sin(math.pi * (k + 0.5) / n) ** 2      # eased slope: no kink at the joints
                p = p + F * DS + np.array([0, -drop * w, 0])
                F = _rot(F, np.array([0.0, 1.0, 0.0]), d)
                pts.append(p.copy()); ups.append(U.copy()); tags.append(tag or "turn")
                banks.append(0.0)
        elif kind == "loop":
            n = int(2 * math.pi * a["r"] / DS)
            R = np.cross(F, U)
            d = 2 * math.pi / n
            Fh, Uh = F.copy(), U.copy()
            for k in range(n):
                shift = a["shift"] * (0.5 - 0.5 * math.cos(math.pi * (k + 1) / n)) - a["shift"] * (0.5 - 0.5 * math.cos(math.pi * k / n))
                p = p + Fh * DS + R * shift
                Fh = _rot(Fh, R, d)
                Uh = _rot(Uh, R, d)
                pts.append(p.copy()); ups.append(Uh.copy()); banks.append(0.0); tags.append("loop")
            F, U = Fh, Uh
    P = np.array(pts)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    Ut = np.array(ups)
    # smooth bank, apply around the tangent, re-orthogonalise
    b = np.array(banks) if bank is None else np.asarray(bank)
    k = np.exp(-0.5 * (np.arange(-60, 61) / 25.0) ** 2)
    b = np.convolve(np.pad(b, 60, mode="edge"), k / k.sum(), "valid")
    Uo = []
    for t, u, bb in zip(T, Ut, b):
        u = u - t * np.dot(u, t)
        u /= np.linalg.norm(u)
        u = _rot(u, t, bb)
        Uo.append(u)
    Uo = np.array(Uo)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    return {"P": P, "T": T, "U": Uo, "s": s, "tags": tags}


def build_track(sections=SECTIONS, iters=3):
    """Banked turns: tilt the track so that gravity + centripetal force point straight into it
    (like a real velodrome) - computed from the ball's actual speed, iterated to convergence."""
    tr = _build_raw(sections)
    bank = np.zeros(len(tr["P"]))
    for _ in range(iters):
        sim = simulate(tr, flight=False)
        ss = np.array([r[4] for r in sim["rec"]])
        vv = np.array([np.linalg.norm(r[2]) for r in sim["rec"]])
        v = np.interp(tr["s"], ss, vv)
        base = _build_raw(sections)
        dT = np.gradient(base["T"], axis=0) / np.gradient(base["s"])[:, None]
        want = v[:, None] ** 2 * dT + np.array([0, G, 0])
        new = np.zeros(len(bank))
        for i, (t, u, w, tag) in enumerate(zip(base["T"], base["U"], want, base["tags"])):
            if tag != "turn":
                continue
            w = w - t * np.dot(w, t)
            w /= np.linalg.norm(w)
            new[i] = math.atan2(np.dot(np.cross(u, w), t), np.dot(u, w))
        bank = new
        tr = _build_raw(sections, bank)
    return tr


def _interp(track, s):
    i = int(np.searchsorted(track["s"], s) - 1)
    i = max(0, min(len(track["s"]) - 2, i))
    u = (s - track["s"][i]) / max(1e-9, track["s"][i + 1] - track["s"][i])
    out = {}
    for key in ("P", "T", "U"):
        v = track[key][i] * (1 - u) + track[key][i + 1] * u
        out[key] = v / np.linalg.norm(v) if key != "P" else v
    out["tag"] = track["tags"][i]
    out["i"] = i
    return out


def simulate(track, v0=0.9, cup_drop=1.55, seconds=16.0, flight=True):
    """Returns per-sim-step records (t, pos, vel, on_track, s) + events + cup position."""
    s, v, t = 0.0, v0, 0.0
    L = track["s"][-1]
    rec = []
    min_normal = 1e9
    events = []
    last_tag = ""
    while s < L - 1e-6:
        q = _interp(track, s)
        a = -(5.0 / 7.0) * G * q["T"][1] - 0.035 - 0.006 * v * v
        # normal force / m along U: v^2 * (dT/ds . U) + g * U_y  (must stay > 0)
        i = q["i"]
        j = min(len(track["s"]) - 2, i + 1)
        dT = (track["T"][j + 1] - track["T"][j - 1]) / (track["s"][j + 1] - track["s"][j - 1]) if j > 0 else 0 * q["T"]
        nf = v * v * float(np.dot(dT, q["U"])) + G * q["U"][1]
        min_normal = min(min_normal, nf)
        if q["tag"] != last_tag:
            events.append((t, "enter_" + (q["tag"] or "track"), s))
            last_tag = q["tag"]
        rec.append((t, q["P"] + q["U"] * 0.0, q["T"] * v, True, s, q["U"]))
        v = max(0.05, v + a * SIM_DT)
        s += v * SIM_DT
        t += SIM_DT
    if not flight:
        return {"rec": rec, "min_normal": min_normal}
    # ballistic flight
    q = _interp(track, L)
    pos = q["P"].copy()
    vel = q["T"] * v
    events.append((t, "launch", L))
    rim_y = pos[1] - cup_drop
    cup = None
    while t < seconds:
        prev = pos.copy()
        vel = vel + np.array([0, -G, 0]) * SIM_DT - vel * 0.006 * np.linalg.norm(vel) * SIM_DT
        pos = pos + vel * SIM_DT
        t += SIM_DT
        if cup is None and prev[1] >= rim_y > pos[1] and vel[1] < 0:
            u = (prev[1] - rim_y) / (prev[1] - pos[1])
            cup = prev + (pos - prev) * u
            events.append((t, "rim", 0))
            break
        rec.append((t, pos.copy(), vel.copy(), False, L, np.array([0, 1.0, 0])))
    return {"rec": rec, "events": events, "cup": cup, "min_normal": min_normal, "launch_v": vel,
            "t_rim": t, "v_rim": vel}


CUP_R_IN, CUP_DEPTH = 0.30, 0.52


def settle_in_cup(cup, t_rim, v_rim, seconds=16.0):
    """Ball inside the cup (real collisions): cylinder wall + floor with restitution, rolling friction,
    a very shallow dish that centres it at the end. cup = the point where the flight crosses the rim."""
    floor_y = cup[1] - CUP_DEPTH + BALL_R
    hv = np.array([v_rim[0], v_rim[2]])
    centre = np.array([cup[0], cup[2]]) + hv / np.linalg.norm(hv) * 0.10   # ball enters on the near side
    out, ev = [], []
    t = t_rim
    pos = np.array([cup[0] - centre[0], cup[1], cup[2] - centre[1]])
    vel = v_rim.copy()
    lim = CUP_R_IN - BALL_R
    on_floor = False
    while t < seconds:
        vel[1] -= G * SIM_DT
        if on_floor:
            h = vel[[0, 2]]
            sp = np.linalg.norm(h)
            if sp > 1e-6:
                h = h * max(0.0, sp - 0.35 * SIM_DT) / sp
            h = h - 2.5 * pos[[0, 2]] * SIM_DT                      # shallow dish
            vel[0], vel[2] = h
        pos = pos + vel * SIM_DT
        if pos[1] < floor_y:
            pos[1] = floor_y
            if vel[1] < -0.3:
                ev.append((t, "cup_floor", -vel[1]))
                vel[1] = -vel[1] * 0.34
                vel[0] *= 0.8
                vel[2] *= 0.8
            else:
                vel[1] = 0.0
                on_floor = True
        r = math.hypot(pos[0], pos[2])
        if r > lim:
            n = np.array([pos[0] / r, 0.0, pos[2] / r])
            vn = float(np.dot(vel, n))
            if vn > 0:
                if vn > 0.25:
                    ev.append((t, "cup_wall", vn))
                vel = vel - (1 + 0.38) * vn * n
                vel[[0, 2]] *= 0.9
            pos[0], pos[2] = n[0] * lim, n[2] * lim
        out.append((t, np.array([centre[0] + pos[0], pos[1], centre[1] + pos[2]]), vel.copy(), False, -1,
                    np.array([0, 1.0, 0])))
        t += SIM_DT
    return out, ev, floor_y, np.array([centre[0], cup[1], centre[1]])


def full_run():
    tr = build_track()
    sim = simulate(tr)
    cup = sim["cup"].copy()
    rest, ev, floor_y, cup_c = settle_in_cup(cup, sim["t_rim"], sim["v_rim"])
    return {"track": tr, "rec": sim["rec"] + rest, "events": sim["events"] + ev, "cup": cup_c,
            "min_normal": sim["min_normal"], "t_rim": sim["t_rim"], "floor_y": floor_y}


if __name__ == "__main__":
    r = full_run()
    print("track length", round(r["track"]["s"][-1], 2), "min normal", round(r["min_normal"], 3))
    for e in r["events"]:
        print(round(e[0], 2), e[1], round(e[2], 2))
    print("cup", r["cup"], "t_rim", round(r["t_rim"], 2))
    P = r["track"]["P"]
    print("bbox", P.min(0).round(2), P.max(0).round(2))
