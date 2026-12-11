"""Full-length 3D ball parkour course (Format 4, ~42 s): several rails joined by real jumps.

Same physics as track3d (rolling sphere a = 5/7 g sin(theta) - rolling resistance - air drag,
banked turns computed from the real speed, normal force checked), plus:
  * jumps: a rail ends, the ball flies ballistically; the next rail is built to start exactly on the
    trajectory, tangent to it (landing ramp), so landings are smooth and believable,
  * chain lifts: pushers carry the ball up at constant speed (like a roller-coaster lift hill),
  * blade straights: several pendulum blades whose phase is set from the ball's real passing time,
  * the final jump lands in a cup with real wall/floor collisions (track3d.settle_in_cup).
"""
from __future__ import annotations

import math

import numpy as np

from butterfly.parkour import track3d as T3

G, BALL_R, DS, SIM_DT = T3.G, T3.BALL_R, T3.DS, T3.SIM_DT
_rot = T3._rot
Y = np.array([0.0, 1.0, 0.0])
V_LIFT = 1.5

# ---------------------------------------------------------------------------- course layout
# each piece: (sections, jump) ; jump = drop below the launch point where the next rail starts
COURSE = [
    # A: hook (blade at 0.5 s), helix, kicker -> jump 1
    ([("pitch", {"r": 2.4, "ang": -36}),
      ("straight", {"len": 2.0, "tag": "blade", "blades": [(0.55, 0.13)]}),
      ("pitch", {"r": 2.4, "ang": 36}),
      ("straight", {"len": 0.6}),
      ("yaw", {"r": 2.7, "ang": 360, "drop": 2.2, "tag": "helix"}),
      ("straight", {"len": 1.0}),
      ("pitch", {"r": 1.6, "ang": 22, "tag": "kicker"})], {"drop": 0.7}),
    # B: loop, lift 1, zig-zag wall, kicker -> jump 2
    ([("level", {"r": 2.2}),
      ("straight", {"len": 1.4}),
      ("loop", {"r": 1.0, "shift": 0.75}),
      ("straight", {"len": 1.0}),
      ("yaw", {"r": 3.2, "ang": 100, "drop": 0.3}),
      ("straight", {"len": 0.4}),
      ("pitch", {"r": 2.5, "ang": 30}),
      ("straight", {"len": 8.0, "tag": "lift"}),
      ("pitch", {"r": 3.5, "ang": -30, "tag": "lift"}),
      ("straight", {"len": 0.6}),
      ("pitch", {"r": 4.0, "ang": -8, "tag": "zig"}), ("straight", {"len": 2.2, "tag": "zig"}),
      ("pitch", {"r": 4.0, "ang": 8, "tag": "zig"}), ("yaw", {"r": 1.1, "ang": 180, "drop": 0.35, "tag": "zigturn"}),
      ("pitch", {"r": 4.0, "ang": -8, "tag": "zig"}), ("straight", {"len": 2.2, "tag": "zig"}),
      ("pitch", {"r": 4.0, "ang": 8, "tag": "zig"}), ("yaw", {"r": 1.1, "ang": 180, "drop": 0.35, "tag": "zigturn"}),
      ("pitch", {"r": 4.0, "ang": -8, "tag": "zig"}), ("straight", {"len": 2.2, "tag": "zig"}),
      ("pitch", {"r": 4.0, "ang": 8, "tag": "zig"}),
      ("straight", {"len": 0.8}),
      ("pitch", {"r": 1.6, "ang": 20, "tag": "kicker"})], {"drop": 0.6}),
    # C: humps, blade gauntlet, S-curves, lift 2, big drop, loop 2, final kicker -> cup
    ([("level", {"r": 2.2}),
      ("straight", {"len": 0.8}),
      ("pitch", {"r": 5.0, "ang": 11}), ("pitch", {"r": 5.0, "ang": -22}), ("pitch", {"r": 5.0, "ang": 11}),
      ("straight", {"len": 4.2, "tag": "blade", "blades": [(0.2, -0.16), (0.5, 0.12), (0.8, -0.13)]}),
      ("yaw", {"r": 3.0, "ang": -120, "drop": 0.5}),
      ("yaw", {"r": 3.0, "ang": 120, "drop": 0.5}),
      ("straight", {"len": 0.4}),
      ("pitch", {"r": 2.5, "ang": 30}),
      ("straight", {"len": 7.0, "tag": "lift"}),
      ("pitch", {"r": 3.5, "ang": -30, "tag": "lift"}),
      ("straight", {"len": 0.4}),
      ("pitch", {"r": 2.6, "ang": -36}),
      ("straight", {"len": 3.6}),
      ("pitch", {"r": 2.6, "ang": 36}),
      ("straight", {"len": 0.6}),
      ("loop", {"r": 0.95, "shift": -0.75, "tag": "loop2"}),
      ("straight", {"len": 1.0}),
      ("yaw", {"r": 3.4, "ang": -90, "drop": 0.6}),
      ("straight", {"len": 0.8}),
      ("pitch", {"r": 1.8, "ang": 26, "tag": "kicker"})], {"cup": 1.5}),
]
START = np.array([0.0, 9.0, 0.0])
V0 = 2.0


def build_rail(sections, p0, F0, U0, bank=None):
    p, F, U = p0.copy(), F0 / np.linalg.norm(F0), U0 / np.linalg.norm(U0)
    pts, ups, banks, tags = [p.copy()], [U.copy()], [0.0], [sections[0][1].get("tag", "")]
    blades = []

    def push(tag):
        pts.append(p.copy())
        ups.append(U.copy())
        banks.append(0.0)
        tags.append(tag)
    for kind, a in sections:
        tag = a.get("tag", "")
        if kind == "straight":
            n = int(a["len"] / DS)
            i0 = len(pts)
            for _ in range(n):
                p = p + F * DS
                push(tag)
            for frac, delay in a.get("blades", []):
                blades.append({"i": i0 + int(frac * n), "delay": delay})
        elif kind in ("pitch", "level"):
            ang = math.radians(a["ang"]) if kind == "pitch" else -math.asin(max(-1, min(1, F[1])))
            n = max(1, int(abs(ang) * a["r"] / DS))
            R = np.cross(F, U)
            d = ang / n
            for _ in range(n):
                p = p + F * DS
                F = _rot(F, R, d)
                U = _rot(U, R, d)
                push(tag)
        elif kind == "yaw":
            ang = math.radians(a["ang"])
            n = int(abs(ang) * a["r"] / DS)
            d = ang / n
            drop = a.get("drop", 0.0) / n
            for k in range(n):
                w = 2.0 * math.sin(math.pi * (k + 0.5) / n) ** 2
                p = p + F * DS + np.array([0, -drop * w, 0])
                F = _rot(F, Y, d)
                U = _rot(U, Y, d)
                push(tag or "turn")
        elif kind == "loop":
            n = int(2 * math.pi * a["r"] / DS)
            R = np.cross(F, U)
            d = 2 * math.pi / n
            for k in range(n):
                sh = a["shift"] * (0.5 - 0.5 * math.cos(math.pi * (k + 1) / n)) - \
                    a["shift"] * (0.5 - 0.5 * math.cos(math.pi * k / n))
                p = p + F * DS + R * sh
                F = _rot(F, R, d)
                U = _rot(U, R, d)
                push(tag or "loop")
    P = np.array(pts)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    b = np.zeros(len(P)) if bank is None else np.asarray(bank)
    k = np.exp(-0.5 * (np.arange(-60, 61) / 25.0) ** 2)
    b = np.convolve(np.pad(b, 60, mode="edge"), k / k.sum(), "valid")
    Uo = []
    for t, u, bb in zip(T, ups, b):
        u = u - t * np.dot(u, t)
        u /= np.linalg.norm(u)
        Uo.append(_rot(u, t, bb))
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    return {"P": P, "T": T, "U": np.array(Uo), "s": s, "tags": tags, "blades": blades}


def roll(tr, v0, t0=0.0):
    """Roll along one rail. Returns records (t, pos, vel, on_rail, s, U, rail_id) + exit speed."""
    s, v, t = 0.0, v0, t0
    L = tr["s"][-1]
    rec, ev = [], []
    min_n = 1e9
    where = None
    last = None
    dT = np.gradient(tr["T"], axis=0) / np.maximum(1e-9, np.gradient(tr["s"]))[:, None]
    kap = (dT * tr["U"]).sum(1)
    while s < L - 1e-6:
        i = int(min(len(tr["s"]) - 2, max(0, np.searchsorted(tr["s"], s) - 1)))
        u = (s - tr["s"][i]) / max(1e-9, tr["s"][i + 1] - tr["s"][i])
        P = tr["P"][i] * (1 - u) + tr["P"][i + 1] * u
        Tt = tr["T"][i] * (1 - u) + tr["T"][i + 1] * u
        Tt /= np.linalg.norm(Tt)
        U = tr["U"][i]
        tag = tr["tags"][i]
        if tag != last:
            ev.append((t, "enter_" + (tag or "track"), s))
            last = tag
        a = -(5.0 / 7.0) * G * Tt[1] - 0.03 - 0.006 * v * v
        lift = tag == "lift"
        if lift and v <= V_LIFT + 1e-6:
            a, v = 0.0, V_LIFT
        if not lift:
            nf = v * v * kap[i] + G * U[1]
            if nf < min_n:
                min_n, where = nf, (tag, round(s, 2), round(t, 2), round(v, 2))
        rec.append((t, P, Tt * v, True, s, U))
        v = max(0.05, v + a * SIM_DT)
        s += v * SIM_DT
        t += SIM_DT
    roll.where = where
    return rec, ev, v, t, min_n


def bank_rail(sections, p0, F0, U0, v0, iters=3):
    tr = build_rail(sections, p0, F0, U0)
    for _ in range(iters):
        rec, _, _, _, _ = roll(tr, v0)
        ss = np.array([r[4] for r in rec])
        vv = np.array([np.linalg.norm(r[2]) for r in rec])
        v = np.interp(tr["s"], ss, vv)
        base = build_rail(sections, p0, F0, U0)
        dT = np.gradient(base["T"], axis=0) / np.gradient(base["s"])[:, None]
        want = v[:, None] ** 2 * dT + np.array([0, G, 0])
        new = np.zeros(len(base["P"]))
        for i, (t, u, w, tag) in enumerate(zip(base["T"], base["U"], want, base["tags"])):
            if tag not in ("turn", "helix", "zigturn"):
                continue
            w = w - t * np.dot(w, t)
            w /= np.linalg.norm(w)
            new[i] = math.atan2(np.dot(np.cross(u, w), t), np.dot(u, w))
        tr = build_rail(sections, p0, F0, U0, new)
    return tr


def fly(p, vel, t, stop_y, rail_id):
    """Ballistic flight until the ball descends through stop_y."""
    rec = []
    while True:
        prev = p.copy()
        vel = vel + np.array([0, -G, 0]) * SIM_DT - vel * 0.006 * np.linalg.norm(vel) * SIM_DT
        p = p + vel * SIM_DT
        t += SIM_DT
        if prev[1] >= stop_y > p[1] and vel[1] < 0:
            u = (prev[1] - stop_y) / (prev[1] - p[1])
            return rec, prev + (p - prev) * u, vel, t
        rec.append((t, p.copy(), vel.copy(), False, -1.0, Y.copy()))


def build_course(course=COURSE, start=START, v0=V0):
    p, F, U = start.copy(), np.array([1.0, 0, 0]), Y.copy()
    t, v = 0.0, v0
    rails, recs, events, blades = [], [], [], []
    min_n = 1e9
    cup = None
    for ri, (sections, jump) in enumerate(course):
        tr = bank_rail(sections, p, F, U, v)
        rec, ev, v_end, t_end, mn = roll(tr, v, t)
        if mn < min_n:
            min_n = mn
            print("min normal rail", ri, round(mn, 2), roll.where)
        tr["t0"] = t
        rails.append(tr)
        recs += [r + (ri,) for r in rec]
        events += ev
        # blades: real passing time of the ball -> phase
        ts = np.array([r[0] for r in rec])
        ss = np.array([r[4] for r in rec])
        for b in tr["blades"]:
            tp = float(np.interp(tr["s"][b["i"]], ss, ts))
            blades.append({"P": tr["P"][b["i"]], "T": tr["T"][b["i"]], "U": tr["U"][b["i"]],
                           "t_pass": tp, "phase": tp + b["delay"]})
        q_end = tr["P"][-1]
        vel = tr["T"][-1] * v_end
        events.append((t_end, "launch", ri))
        if "cup" in jump:
            frec, hit, vel_hit, t_hit = fly(q_end, vel, t_end, q_end[1] - jump["cup"], ri)
            recs += [r + (ri,) for r in frec]
            events.append((t_hit, "rim", ri))
            rest, cev, floor_y, cup = T3.settle_in_cup(hit, t_hit, vel_hit, seconds=t_hit + 6.0)
            recs += [r + (ri,) for r in rest]
            events += cev
            t_rim = t_hit
            break
        frec, hit, vel_hit, t_hit = fly(q_end, vel, t_end, q_end[1] - jump["drop"], ri)
        recs += [r + (ri,) for r in frec]
        events.append((t_hit, "land", ri + 1))
        p = hit
        F = vel_hit / np.linalg.norm(vel_hit)
        U = Y - F * np.dot(Y, F)
        U /= np.linalg.norm(U)
        v = float(np.linalg.norm(vel_hit))
        t = t_hit
    return {"rails": rails, "rec": recs, "events": sorted(events, key=lambda e: e[0]), "blades": blades,
            "cup": cup, "t_rim": t_rim, "min_normal": min_n}


def clearance(course):
    """Smallest distance between track samples that are far apart along the course (self-intersection)."""
    pts, idx = [], []
    off = 0.0
    for r in course["rails"]:
        sel = np.arange(0, len(r["P"]), 8)
        pts.append(r["P"][sel])
        idx.append(r["s"][sel] + off)
        off += r["s"][-1] + 50
    P = np.vstack(pts)
    S = np.concatenate(idx)
    best = (1e9, None)
    for i in range(len(P)):
        d = np.linalg.norm(P - P[i], axis=1)
        far = np.abs(S - S[i]) > 2.5
        if far.any():
            j = np.argmin(np.where(far, d, 1e9))
            if d[j] < best[0]:
                best = (d[j], (P[i].round(2), P[j].round(2)))
    return best


if __name__ == "__main__":
    c = build_course()
    print("min normal", round(c["min_normal"], 3), "t_rim", round(c["t_rim"], 2), "cup", c["cup"].round(2))
    for e in c["events"]:
        if not e[1].startswith("cup"):
            print(round(e[0], 2), e[1])
    allP = np.vstack([r["P"] for r in c["rails"]])
    print("bbox", allP.min(0).round(2), allP.max(0).round(2))
    print("clearance", clearance(c))
    print("blades", [(round(b["t_pass"], 2)) for b in c["blades"]])


# ---------------------------------------------------------------------------- variant 2: "Sunset Sprint"
COURSE_SUNSET = [
    # A: hook - the ball is already racing at a kicker and jumps a gap within the first second
    ([("pitch", {"r": 2.6, "ang": -28}),
      ("straight", {"len": 1.0}),
      ("pitch", {"r": 1.8, "ang": 40, "tag": "kicker"})], {"drop": 1.0}),
    # B: blade pair, double loop, lift, long 540 deg spiral, kicker -> big gap
    ([("level", {"r": 2.4}),
      ("straight", {"len": 0.6}),
      ("straight", {"len": 2.6, "tag": "blade", "blades": [(0.3, 0.12), (0.72, -0.14)]}),
      ("yaw", {"r": 3.0, "ang": 90, "drop": 0.5}),
      ("straight", {"len": 1.0}),
      ("loop", {"r": 1.0, "shift": 0.75}),
      ("straight", {"len": 0.5}),
      ("loop", {"r": 0.9, "shift": 0.75, "tag": "loop2"}),
      ("straight", {"len": 1.0}),
      ("yaw", {"r": 3.2, "ang": -120, "drop": 0.4}),
      ("straight", {"len": 0.4}),
      ("pitch", {"r": 2.5, "ang": 30}),
      ("straight", {"len": 7.0, "tag": "lift"}),
      ("pitch", {"r": 3.5, "ang": -30, "tag": "lift"}),
      ("straight", {"len": 0.6}),
      ("yaw", {"r": 2.6, "ang": 360, "drop": 3.0, "tag": "helix"}),
      ("straight", {"len": 1.0}),
      ("pitch", {"r": 1.6, "ang": 24, "tag": "kicker"})], {"drop": 0.8}),
    # C: humps, 4-blade gauntlet, S-curves, lift 2, steep drop, final kicker -> cup
    ([("level", {"r": 2.4}),
      ("straight", {"len": 0.6}),
      ("pitch", {"r": 8.0, "ang": 9}), ("pitch", {"r": 8.0, "ang": -18}), ("pitch", {"r": 8.0, "ang": 9}),
      ("straight", {"len": 5.0, "tag": "blade", "blades": [(0.15, 0.13), (0.38, -0.15), (0.62, 0.11), (0.85, -0.12)]}),
      ("yaw", {"r": 3.0, "ang": 110, "drop": 0.5}),
      ("yaw", {"r": 3.0, "ang": -110, "drop": 0.5}),
      ("straight", {"len": 0.4}),
      ("pitch", {"r": 2.5, "ang": 30}),
      ("straight", {"len": 6.0, "tag": "lift"}),
      ("pitch", {"r": 3.5, "ang": -30, "tag": "lift"}),
      ("straight", {"len": 0.4}),
      ("pitch", {"r": 2.6, "ang": -40}),
      ("straight", {"len": 3.4}),
      ("pitch", {"r": 2.6, "ang": 40}),
      ("straight", {"len": 1.2}),
      ("yaw", {"r": 3.4, "ang": 80, "drop": 0.5}),
      ("straight", {"len": 0.8}),
      ("pitch", {"r": 1.8, "ang": 26, "tag": "kicker"})], {"cup": 1.5}),
]
START_SUNSET = np.array([0.0, 10.0, 0.0])
V0_SUNSET = 2.6
