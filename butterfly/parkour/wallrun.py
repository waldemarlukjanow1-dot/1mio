"""Format 5 - musical wall parkour ("Jingle Wall").

A glass marble bounces down a decorated wall from bar to bar. EVERY BAR HIT IS THE NEXT MELODY NOTE.
The course is not keyframed: it is solved from the music.

    music  -> hit times t_i (exact beats of the melody)
    state  -> (position, velocity, spin) of the ball when it reaches hit i
    choice -> tilt of bar i (+ where along the bar the ball touches)
    physics-> impulse bounce (restitution + Coulomb friction + spin) -> ballistic flight
    place  -> bar i+1 is put exactly where the ball IS at t_{i+1}

A beam search picks the tilt per note so that the run stays in a vertical band, keeps a pleasant speed,
zig-zags back and forth and never touches anything it should not (clearance check against every bar,
wire chute and path segment). Long notes (whole notes) use a wire chute: the ball is caught
tangentially, swings through a U and is launched back the other way. The final note lands in a gift box.

Because the bars are placed on the real trajectory, the run IS the simulation. `verify()` re-runs an
independent fixed-step collision simulation against all bars to prove it (hit times, no extra contacts).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# ----------------------------------------------------------------------------- music
DUR = {"s": 0.25, "e": 0.5, "e.": 0.75, "q": 1.0, "q.": 1.5, "h": 2.0, "h.": 3.0, "w": 4.0}
NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# James Lord Pierpont - Jingle Bells (1857, public domain). Chorus first (instant hook), then the verse,
# which leads straight back into the chorus -> the music loops seamlessly.
SONGS = {
    "jingle_bells_full": {
        "bpm": 176,
        "melody": """
        E5 q E5 q E5 h | E5 q E5 q E5 h | E5 q G5 q C5 q. D5 e | E5 w |
        F5 q F5 q F5 q. F5 e | F5 q E5 q E5 q E5 e E5 e | E5 q D5 q D5 q E5 q | D5 h G5 h |
        E5 q E5 q E5 h | E5 q E5 q E5 h | E5 q G5 q C5 q. D5 e | E5 w |
        F5 q F5 q F5 q. F5 e | F5 q E5 q E5 q E5 e E5 e | G5 q G5 q F5 q D5 q | C5 w |
        G4 q E5 q D5 q C5 q | G4 h. G4 e G4 e | G4 q E5 q D5 q C5 q | A4 w |
        A4 q F5 q E5 q D5 q | B4 w | G5 q G5 q F5 q D5 q | E5 w |
        G4 q E5 q D5 q C5 q | G4 h. G4 e G4 e | G4 q E5 q D5 q C5 q | A4 h. A4 q |
        A4 q F5 q E5 q D5 q | G5 q G5 q G5 q G5 q | A5 q G5 q F5 q D5 q | C5 w
        """,
        "chords": "C C C C F C D7 G7 C C C C F C G7 C C C C F Dm G7 G7 C C C C F Dm C G7 C",
    },
}

CHORD_TONES = {"C": [0, 4, 7], "F": [5, 9, 0], "G7": [7, 11, 2, 5], "D7": [2, 6, 9, 0], "Dm": [2, 5, 9]}


def midi(name: str) -> int:
    pc = NAMES[name[0]]
    rest = name[1:]
    acc = 0
    while rest and rest[0] in "#b":
        acc += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    return 12 * (int(rest) + 1) + pc + acc


def parse_song(song: dict):
    """-> list of (beat, midi, beats), total beats."""
    toks = song["melody"].replace("|", " ").split()
    notes, beat = [], 0.0
    for name, d in zip(toks[0::2], toks[1::2]):
        notes.append((beat, midi(name), DUR[d]))
        beat += DUR[d]
    return notes, beat


# ----------------------------------------------------------------------------- config
DEFAULT = {
    "seed": 11,
    "song": "jingle_bells_full",
    "lead": 0.25,                  # first hit this many seconds after frame 0 (ball already flying)
    "ball": {"radius": 0.1, "restitution": 0.72, "friction": 0.3, "inertia": 0.4, "rail_halfgap": 0.06},
    "gravity": 10.0,               # units/s^2 (ball radius 0.1 -> 100 radii/s^2, marble-like hops)
    "start_velocity": [0.9, -3.2],
    "course": {
        "band": 1.15,              # |x| the ball path should stay within (camera framing)
        "bar_thick": 0.15, "bar_depth": 0.36,
        "bar_len": [0.8, 0.52],   # long for low notes, short for high notes (like a xylophone)
        "margin": 0.035,           # free space between the ball and anything it does not touch
        "drop_rate": 1.05,         # preferred descent in units per second
        "speed": [2.0, 4.3],       # preferred speed band before each hit
        "zigzag": 0.3,             # reward for reversing horizontal direction
        "chute_min_gap": 99.0,     # notes at least this long (s) may use a wire chute (off: fills instead)
        "beam": 24,
    },
    "box": {"half_width": [0.2, 0.26, 0.32], "height": 0.34, "restitution": 0.38},
}


def load_config(path: str | Path | None = None) -> dict:
    cfg = json.loads(json.dumps(DEFAULT))
    if path:
        user = json.loads(Path(path).read_text())
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


# ----------------------------------------------------------------------------- physics primitives
def perp(v):
    return np.array([v[1], -v[0]])


def bounce(v, w, n, e, mu, k, R):
    """Impulse response of a solid sphere hitting a surface with outward normal n.
    v: velocity, w: spin (CCW +). Tangential impulse sticks the contact point if friction allows."""
    t = perp(n)
    vn = float(v @ n)
    jn = -(1.0 + e) * vn
    slip = float(v @ t) + R * w
    jt = -slip / (1.0 + 1.0 / k)
    jt = max(-mu * jn, min(mu * jn, jt))
    return v + jn * n + jt * t, w + jt / (k * R)


def obb_dist(P, C, T, N, HL, TH):
    """distances (len(P), len(C)) from points to oriented boxes (centre, tangent, normal, half len, thickness)."""
    if len(C) == 0 or len(P) == 0:
        return np.full((len(P), len(C)), np.inf)
    d = P[:, None, :] - C[None, :, :]
    lx = np.abs(np.einsum("ijk,jk->ij", d, T)) - HL[None, :]
    ly = np.abs(np.einsum("ijk,jk->ij", d, N)) - TH[None, :] / 2
    return np.hypot(np.maximum(lx, 0), np.maximum(ly, 0)) + np.minimum(np.maximum(lx, ly), 0)


@dataclass
class Bar:
    c: np.ndarray       # centre (2D, wall plane)
    t: np.ndarray       # unit tangent
    n: np.ndarray       # unit normal of the hit (top) face
    hl: float
    th: float
    pitch: int
    t_hit: float
    contact: np.ndarray
    kind: str = "bar"   # bar | box
    extra: dict = field(default_factory=dict)


@dataclass
class Seg:
    kind: str           # flight | chute | settle
    t0: float
    t1: float
    p0: np.ndarray = None
    v0: np.ndarray = None
    w: float = 0.0
    a0: float = 0.0     # rotation angle at t0
    samples: np.ndarray = None  # (k, 4): t, x, y, angle  (chute / settle)
    extra: dict = field(default_factory=dict)

    def pos(self, t):
        if self.kind == "flight":
            dt = t - self.t0
            return self.p0 + self.v0 * dt + np.array([0.0, -0.5 * G_CUR[0] * dt * dt])
        s = self.samples
        return np.array([np.interp(t, s[:, 0], s[:, 1]), np.interp(t, s[:, 0], s[:, 2])])

    def angle(self, t):
        if self.kind == "flight":
            return self.a0 + self.w * (t - self.t0)
        return float(np.interp(t, self.samples[:, 0], self.samples[:, 3]))


G_CUR = [4.0]
REJ = __import__("collections").Counter()


# ----------------------------------------------------------------------------- planner
class Node:
    __slots__ = ("parent", "i", "t", "p", "v", "w", "a", "cost", "bar", "seg", "chute", "vx_sign", "depth", "seg_samples", "fixed")

    def __init__(self, parent, i, t, p, v, w, a, cost, bar=None, seg=None, chute=None, vx_sign=0):
        self.parent, self.i, self.t, self.p, self.v, self.w, self.a = parent, i, t, p, v, w, a
        self.cost, self.bar, self.seg, self.chute, self.vx_sign = cost, bar, seg, chute, vx_sign
        self.depth = 0 if parent is None else parent.depth + 1
        self.fixed = None


class Planner:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        b, c = cfg["ball"], cfg["course"]
        self.R, self.e, self.mu, self.k = b["radius"], b["restitution"], b["friction"], b["inertia"]
        self.hg = b["rail_halfgap"]
        self.r_eff = math.sqrt(self.R ** 2 - self.hg ** 2)
        self.G = cfg["gravity"]
        G_CUR[0] = self.G
        self.g = np.array([0.0, -self.G])
        self.c = c
        self.rng = np.random.default_rng(cfg["seed"])
        song = SONGS[cfg["song"]]
        self.song = song
        self.spb = 60.0 / song["bpm"]
        notes, self.total_beats = parse_song(song)
        lead = cfg["lead"]
        # long notes (> 2 beats) would need impossible flights: the melody note keeps ringing and the ball
        # adds soft fill hits on chord tones (beat 3 and 4 of a whole note), like a music-box arrangement.
        chords = song["chords"].split()
        self.notes, self.kinds = [], []
        for b_, m, d in notes:
            self.notes.append((lead + b_ * self.spb, m, min(d, 2.0) * self.spb))
            self.kinds.append("melody")
            if d > 2.0 and b_ + d < self.total_beats - 1e-6:
                ch = chords[int(b_ // 4) % len(chords)]
                tones = CHORD_TONES[ch]
                fb = 2.0
                k = 0
                while fb < d - 1e-6:
                    step = 1.0
                    pc = tones[(2 - k) % len(tones)] if k < 2 else tones[0]
                    self.notes.append((lead + (b_ + fb) * self.spb, 60 + pc, step * self.spb))
                    self.kinds.append("fill")
                    fb += step
                    k += 1
        self.loop_len = self.total_beats * self.spb        # music period == video length
        self.alphas = np.radians(np.linspace(-52, 52, 53))

    # ---------------------------------------------------------- geometry helpers
    def bar_len(self, pitch):
        lo, hi = 67, 81
        a, b = self.c["bar_len"]
        return float(a + (b - a) * np.clip((pitch - lo) / (hi - lo), 0, 1))

    def make_bar(self, p, n, pitch, t_hit, off, gap=1.0):
        L = min(self.bar_len(pitch), 0.2 + 1.2 * gap)   # fast notes get short bars (room between them)
        th = self.c["bar_thick"]
        contact = p - n * self.R
        t = perp(n)
        if t[0] < 0:
            t = -t
        c = contact - n * th / 2 + t * off * L / 2
        return Bar(c=c, t=t, n=n, hl=L / 2, th=th, pitch=pitch, t_hit=t_hit, contact=contact)

    def flight_samples(self, p, v, dt, t0):
        k = max(3, int(dt * 120) + 1)
        tau = np.linspace(0, dt, k)
        P = p[None, :] + v[None, :] * tau[:, None] + 0.5 * self.g[None, :] * tau[:, None] ** 2
        return np.column_stack([t0 + tau, P])

    # ---------------------------------------------------------- history access
    def history(self, node, K=26):
        bars, paths, chutes = [], [], []
        n = node
        while n is not None and len(bars) < K:
            if n.bar is not None and not any(b is n.bar for b in bars[-2:]):
                bars.append(n.bar)
            if n.seg is not None:
                paths.append(n.seg_samples)
            if n.chute is not None:
                chutes.append(n.chute)
            n = n.parent
        return bars, paths, chutes

    # ---------------------------------------------------------- clearance
    def bar_arrays(self, bars):
        if not bars:
            z = np.zeros((0, 2))
            return z, z, z, np.zeros(0), np.zeros(0), np.zeros((0, 2))
        return (np.array([b.c for b in bars]), np.array([b.t for b in bars]), np.array([b.n for b in bars]),
                np.array([b.hl for b in bars]), np.array([b.th for b in bars]),
                np.array([[b.t_hit, b.extra.get("t2", b.t_hit)] for b in bars]))

    def path_clear(self, S, bars, extra_bar=None, chutes=(), arrays=None):
        """S: samples (k,3) t,x,y. Every sample must keep R (+margin away from the moment of a bar's hit)."""
        if arrays is not None:
            C, T, N, HL, TH, TT = arrays
        else:
            allb = list(bars) + ([extra_bar] if extra_bar is not None else [])
            C, T, N, HL, TH, TT = self.bar_arrays(allb)
        m = self.c["margin"]
        if len(C):
            d = obb_dist(S[:, 1:3], C, T, N, HL, TH)
            near = np.min(np.abs(S[:, 0:1, None] - TT[None, :, :]), axis=2) < 0.16
            need = np.where(near, self.R - 2e-3, self.R + m)
            if np.any(d < need):
                return False
        W = chutes if isinstance(chutes, np.ndarray) else (np.vstack([c["wire"] for c in chutes]) if len(chutes) else None)
        if W is not None and len(W):
            d = np.linalg.norm(S[:, None, 1:3] - W[None, :, :], axis=2)
            if np.any(d < self.R + m + 0.02):
                return False
        return True

    def hist_arrays(self, bars, paths, chutes):
        """everything the clearance tests need, concatenated once per search node."""
        P = np.vstack([S for S in paths if len(S)]) if any(len(S) for S in paths) else np.zeros((0, 3))
        O = np.vstack([outline(b) for b in bars]) if bars else np.zeros((0, 2))
        W = np.vstack([c["wire"] for c in chutes]) if chutes else np.zeros((0, 2))
        return dict(P=P, O=O, W=W, B=self.bar_arrays(bars), bars=bars)

    def bar_clear(self, bar, H):
        m = self.c["margin"]
        b1 = (bar.c[None], bar.t[None], bar.n[None], np.array([bar.hl]), np.array([bar.th]))
        P = H["P"]
        if len(P):
            sel = np.abs(P[:, 2] - bar.c[1]) < bar.hl + 0.4
            if np.any(sel):
                Q = P[sel]
                d = obb_dist(Q[:, 1:3], *b1)[:, 0]
                near = np.minimum(np.abs(Q[:, 0] - bar.t_hit), np.abs(Q[:, 0] - bar.extra.get("t2", bar.t_hit))) < 0.16
                if np.any(d < np.where(near, self.R - 2e-3, self.R + m)):
                    return False
        if len(H["bars"]):
            C, T, N, HL, TH, _ = H["B"]
            if np.any(obb_dist(outline(bar), C, T, N, HL, TH) < 0.05):
                return False
            if np.any(obb_dist(H["O"], *b1) < 0.05):
                return False
        if len(H["W"]) and np.any(obb_dist(H["W"], *b1) < 0.06):
            return False
        return True

    # ---------------------------------------------------------- chute (wire U)
    def chute(self, pc, vc, tc, Rc, betas, t_end_max):
        """Catch tangentially at pc with velocity vc, roll on a circular wire arc (concave up),
        leave at angle beta past the bottom (one ODE run, one result per beta). Returns list."""
        sp = np.linalg.norm(vc)
        if sp < 0.4:
            return []
        nup = perp(vc) / sp
        if nup[1] < 0:
            nup = -nup
        if nup[1] < 0.25:
            return []
        C = pc + nup * Rc
        r = pc - C
        phi = math.atan2(r[1], r[0])
        if math.sin(phi) > -0.2:
            return []
        tan = np.array([-math.sin(phi), math.cos(phi)])
        om = float(vc @ tan) / Rc
        sgn = 1 if om > 0 else -1
        outs = sorted(-math.pi / 2 + sgn * b for b in betas)
        outs = [o for o in (outs if sgn > 0 else outs[::-1]) if sgn * (o - phi) >= 0.6]  # swing through bottom
        if not outs:
            return []
        f = 1.0 / (1.0 + self.k * self.R ** 2 / self.r_eff ** 2)   # rolling on two wires
        dt = 1 / 400
        t, ang, phi_start = tc, 0.0, phi
        rows = [(t, C[0] + Rc * math.cos(phi), C[1] + Rc * math.sin(phi), ang)]
        res = []
        k_out = 0
        while k_out < len(outs) and t < t_end_max:
            acc = (-self.G * math.cos(phi) / Rc) * f - 0.04 * om - 0.10 * (1 if om > 0 else -1) / Rc
            om_new = om + acc * dt
            if om_new * sgn <= 0.05:
                break
            phi += om_new * dt
            ang += -om_new * Rc / self.r_eff * dt   # rolling without slip on the wires (v / r_eff)
            om, t = om_new, t + dt
            rows.append((t, C[0] + Rc * math.cos(phi), C[1] + Rc * math.sin(phi), ang))
            while k_out < len(outs) and sgn * (phi - outs[k_out]) >= 0:
                pe = C + Rc * np.array([math.cos(phi), math.sin(phi)])
                ve = om * Rc * np.array([-math.sin(phi), math.cos(phi)])
                phis = np.linspace(phi_start, phi, 40)
                wire = C[None, :] + (Rc + self.r_eff) * np.column_stack([np.cos(phis), np.sin(phis)])
                res.append(dict(C=C, Rc=Rc, phi0=float(phi_start), phi1=float(phi), t0=tc, t1=t, pe=pe, ve=ve,
                                spin=-om * Rc / self.r_eff, samples=np.array(rows), wire=wire, sgn=sgn))
                k_out += 1
        return res

    # ---------------------------------------------------------- scoring
    def score(self, node, p_next, v_next, S, v_out, dt, bar_alpha, extra=0.0, band_extra=0.0, hop=False):
        c = self.c
        cost = 0.0
        x = S[:, 1]
        band = c["band"] + band_extra
        over = np.maximum(np.abs(x) - band, 0)
        if np.any(np.abs(x) > band + 0.28):
            REJ["band"] += 1
            return None
        cost += 40 * float(np.max(over)) ** 2 * 10
        if not hop and (v_next[1] > -0.8 or abs(v_next[0]) > 1.6 * abs(v_next[1]) + 0.6):   # must come down onto the next bar
            REJ["down"] += 1
            return None
        sp = float(np.linalg.norm(v_next))
        lo, hi = c["speed"]
        if sp > hi + 1.2 or sp < lo - 0.7:
            REJ["fast" if sp > hi else "slow"] += 1
            return None
        cost += 4.0 * (max(0, lo - sp) + max(0, sp - hi)) ** 2 + 0.6 * max(0, lo + 0.5 - sp)
        dy = p_next[1] - node.p[1]
        cost += 2.5 * (dy + c["drop_rate"] * dt) ** 2 / max(dt, 0.3)
        apex = float(np.max(S[:, 2])) - max(node.p[1], p_next[1])
        cost += 0.6 * max(0.0, apex - 0.9) ** 2
        cost += 0.8 * max(0.0, abs(v_out[0]) - 1.5) ** 2
        sgn = 1 if v_out[0] > 0 else -1
        if node.vx_sign and sgn == node.vx_sign:
            cost += c["zigzag"]
        dx = abs(p_next[0] - node.p[0])
        cost += 0.8 * max(0.0, 0.25 - dx)
        cost += 2.0 * max(0.0, abs(bar_alpha) - math.radians(34))
        cost += 0.8 * (float(np.mean(x)) / c["band"]) ** 2
        cost += extra
        return cost

    # ---------------------------------------------------------- search
    def plan(self, verbose=True):
        cfg = self.cfg
        t0 = self.notes[0][0]
        v_in = np.array(cfg["start_velocity"], float)
        root = Node(None, 0, t0, np.array([0.0, 0.0]), v_in, 0.0, 0.0, 0.0, vx_sign=1 if v_in[0] > 0 else -1)
        root.seg_samples = np.zeros((0, 3))
        nN = len(self.notes)
        B = self.c["beam"]
        levels = [[root]]       # levels[i] = ranked candidate nodes that arrive at note i
        used = [0]              # how many of levels[i] have been expanded already
        i, backtracks = 0, 0
        while i < nN:
            lo = used[i]
            beam = levels[i][lo:lo + B]
            used[i] = lo + len(beam)
            if not beam:                         # this level is exhausted -> go back one more note
                if i == 0:
                    raise RuntimeError("planner: no solution")
                levels.pop()
                used.pop()
                i -= 1
                backtracks += 1
                if backtracks > 5000:
                    raise RuntimeError("planner: too many backtracks")
                continue
            last = i == nN - 1
            kids = []
            for node in beam:
                kids.extend(self.expand(node, i, last))
            if not kids:
                continue                          # try the next batch of this level (or go back)
            kids.sort(key=lambda n: n.cost)
            ranked, seen = [], set()
            for k in kids:
                key = (round(k.p[0] / 0.05), round(k.p[1] / 0.05), round(k.v[0] / 0.12), round(k.v[1] / 0.12))
                if key in seen:
                    continue
                seen.add(key)
                ranked.append(k)
                if len(ranked) >= 6 * B:
                    break
            levels.append(ranked)
            used.append(0)
            i += 1
            if verbose and i % 10 == 0:
                print(f"  note {i:3d}/{nN} t={self.notes[min(i, nN - 1)][0]:6.2f} options={len(ranked)} "
                      f"best={ranked[0].cost:.2f} backtracks={backtracks}")
        beam = levels[nN]
        best = beam[0]
        return self.collect(best)

    def expand(self, node, i, last):
        t_hit, pitch, dur = self.notes[i]
        bars, paths, chutes = self.history(node)
        H = self.hist_arrays(bars, paths, chutes)
        out = []
        if last:
            box = self.place_box(node, bars, paths, chutes, H)
            if box is not None:
                bar, seg, settle = box
                kid = Node(node, i + 1, t_hit + 2.0, settle[-1, 1:3], np.zeros(2), 0.0, 0.0, node.cost, bar=bar,
                           seg=seg)
                kid.seg_samples = settle[:, :3]
                out.append(kid)
            return out
        dt = self.notes[i + 1][0] - t_hit
        use_chute = dur >= self.c["chute_min_gap"] - 1e-6
        gap = min(dt, t_hit - self.notes[i - 1][0]) if i > 0 else dt
        alphas = self.alphas if not use_chute else self.alphas[::2]
        offs = (-0.55, -0.2, 0.2, 0.55)
        if node.fixed is not None:                    # second hop on the same bar: the bar is already there
            fb = node.fixed
            alphas = [math.atan2(fb.n[0], fb.n[1])]
        elif (i + 2 < len(self.notes) and self.notes[i + 1][1] == pitch and dt <= 0.36
              and self.kinds[i] == self.kinds[i + 1]):
            out.extend(self.double_hops(node, i, t_hit, pitch, dt, H))
        for a in alphas:
            n = np.array([math.sin(a), math.cos(a)])
            sp = np.linalg.norm(node.v)
            if float(node.v @ n) > (-0.2 if node.fixed is not None else -0.3 * sp):
                continue
            v_out, w_out = bounce(node.v, node.w, n, self.e, self.mu, self.k, self.R)
            if float(v_out @ n) < 0.25:
                continue
            S = self.flight_samples(node.p, v_out, dt, t_hit)
            p_next = S[-1, 1:3]
            v_next = v_out + self.g * dt
            cost = self.score(node, p_next, v_next, S, v_out, dt, a)
            if node.fixed is not None:
                if cost is None or not self.path_clear(S, None, arrays=H["B"], chutes=H["W"]):
                    continue
                kid = Node(node, i + 1, t_hit + dt, p_next, v_next, w_out, node.a + w_out * dt,
                           node.cost + cost - 0.3, bar=node.fixed,
                           seg=Seg("flight", t_hit, t_hit + dt, node.p.copy(), v_out.copy(), w_out, node.a),
                           vx_sign=1 if v_out[0] > 0 else -1)
                kid.seg_samples = S
                out.append(kid)
                continue
            chute_try = use_chute and round(math.degrees(a)) % 4 == 0
            if cost is None and not chute_try:
                continue
            bar_opts = [self.make_bar(node.p, n, pitch, t_hit, o + self.rng.uniform(-0.08, 0.08), gap) for o in offs]
            bar_opts = [b for b in bar_opts if self.bar_clear(b, H)]
            if not bar_opts:
                continue
            # ---- option A: wire chute (long notes)
            if chute_try:
                for tau1, ch, S, p_next, v_next, cost in self.chute_candidates(node, v_out, t_hit, dt, H, a):
                    for bar in bar_opts:
                        if not self.path_clear(S, [], bar, []):
                            continue
                        if np.any(obb_dist(ch["wire"], bar.c[None], bar.t[None], bar.n[None], np.array([bar.hl]),
                                           np.array([bar.th])) < 0.06):
                            continue
                        tau2 = t_hit + dt - ch["t1"]
                        seg = Seg("chute", t_hit, t_hit + dt, extra=dict(tau1=tau1, ch=ch, v_out=v_out, w_out=w_out,
                                                                           p0=node.p.copy(), a0=node.a))
                        a_end = node.a + w_out * tau1 + ch["samples"][-1, 3] + ch["spin"] * tau2
                        kid = Node(node, i + 1, t_hit + dt, p_next, v_next, ch["spin"], a_end,
                                   node.cost + cost + self.rng.uniform(0, 0.05), bar=bar, seg=seg, chute=ch,
                                   vx_sign=1 if ch["ve"][0] > 0 else -1)
                        kid.seg_samples = S
                        out.append(kid)
                        break
            # ---- option B: free flight (a high lob for long notes, scored worse than a chute)
            if cost is None or not self.path_clear(S, None, arrays=H["B"], chutes=H["W"]):
                continue
            for bar in bar_opts:
                if not self.path_clear(S, [], bar, []):
                    continue
                kid = Node(node, i + 1, t_hit + dt, p_next, v_next, w_out, node.a + w_out * dt,
                           node.cost + cost + self.rng.uniform(0, 0.05),
                           bar=bar, seg=Seg("flight", t_hit, t_hit + dt, node.p.copy(), v_out.copy(), w_out, node.a),
                           vx_sign=1 if v_out[0] > 0 else -1)
                kid.seg_samples = S
                out.append(kid)
        return out

    def double_hops(self, node, i, t_hit, pitch, dt, H):
        """Repeated note, short gap: bounce so that the ball comes back down onto the SAME bar after dt.
        Solves  v_out(alpha) . n(alpha) = G cos(alpha) dt / 2  for the bar tilt alpha."""
        out = []

        def f(a):
            n = np.array([math.sin(a), math.cos(a)])
            vo, wo = bounce(node.v, node.w, n, self.e, self.mu, self.k, self.R)
            return float(vo @ n) - 0.5 * self.G * math.cos(a) * dt, n, vo, wo

        grid = np.radians(np.arange(-50, 50.01, 0.5))
        sp = np.linalg.norm(node.v)
        vals = []
        for a in grid:
            n = np.array([math.sin(a), math.cos(a)])
            vals.append(f(a)[0] if float(node.v @ n) < -0.3 * sp else np.nan)
        for k in range(len(grid) - 1):
            if not (np.isfinite(vals[k]) and np.isfinite(vals[k + 1])) or vals[k] * vals[k + 1] > 0:
                continue
            lo, hi = grid[k], grid[k + 1]
            for _ in range(40):
                mid = 0.5 * (lo + hi)
                if f(lo)[0] * f(mid)[0] <= 0:
                    hi = mid
                else:
                    lo = mid
            a = 0.5 * (lo + hi)
            _, n, v_out, w_out = f(a)
            if float(v_out @ n) < 0.2:
                continue
            S = self.flight_samples(node.p, v_out, dt, t_hit)
            p_next = S[-1, 1:3]
            v_next = v_out + self.g * dt
            c1, c2 = node.p - n * self.R, p_next - n * self.R
            t_ = perp(n) if perp(n)[0] >= 0 else -perp(n)
            s1, s2 = float(c1 @ t_), float(c2 @ t_)
            span = abs(s2 - s1)
            if span < 0.12 or span > 0.9:
                continue
            cost = self.score(node, p_next, v_next, S, v_out, dt, a, hop=True)
            if cost is None:
                continue
            for extra_l, shift in ((0.14, 0.0), (0.22, 0.06), (0.22, -0.06)):
                hl = span / 2 + extra_l
                mid = 0.5 * (c1 + c2) - n * self.c["bar_thick"] / 2 + t_ * shift
                bar = Bar(c=mid, t=t_, n=n, hl=hl, th=self.c["bar_thick"], pitch=pitch, t_hit=t_hit,
                          contact=c1, extra={"t2": t_hit + dt, "contact2": c2})
                if not self.bar_clear(bar, H):
                    continue
                if not self.path_clear(S, None, arrays=H["B"], chutes=H["W"]) or not self.path_clear(S, [], bar, []):
                    continue
                kid = Node(node, i + 1, t_hit + dt, p_next, v_next, w_out, node.a + w_out * dt,
                           node.cost + cost - 0.4, bar=bar,
                           seg=Seg("flight", t_hit, t_hit + dt, node.p.copy(), v_out.copy(), w_out, node.a),
                           vx_sign=node.vx_sign)
                kid.seg_samples = S
                kid.fixed = bar
                out.append(kid)
                break
        return out

    def chute_candidates(self, node, v_out, t_hit, dt, H, a):
        res = []
        for tau1 in (0.12, 0.2, 0.3, 0.42):
            pc = node.p + v_out * tau1 + 0.5 * self.g * tau1 ** 2
            vc = v_out + self.g * tau1
            S1 = self.flight_samples(node.p, v_out, tau1, t_hit)
            for Rc in (0.45, 0.6, 0.8):
                chs = self.chute(pc, vc, t_hit + tau1, Rc, (0.6, 0.85, 1.1, 1.3), t_hit + dt - 0.14)
                REJ["chute_none" if not chs else "chute_some"] += 1
                for ch in chs:
                    tau2 = t_hit + dt - ch["t1"]
                    if not (0.14 <= tau2 <= 0.8):
                        REJ["tau2_" + ("big" if tau2 > 0.8 else "small")] += 1
                        continue
                    S2 = self.flight_samples(ch["pe"], ch["ve"], tau2, ch["t1"])
                    S = np.vstack([S1, ch["samples"][::3, :3], S2])
                    p_next = S2[-1, 1:3]
                    v_next = ch["ve"] + self.g * tau2
                    cost = self.score(node, p_next, v_next, S, ch["ve"], dt, a, extra=-0.8, band_extra=0.6)
                    if cost is None or not self.path_clear(S, None, arrays=H["B"], chutes=H["W"]):
                        REJ["ch_cost" if cost is None else "ch_path"] += 1
                        continue
                    REJ["ch_ok1"] += 1
                    P = H["P"]
                    if len(P):
                        Q = P[(P[:, 2] > ch["wire"][:, 1].min() - 0.3) & (P[:, 2] < ch["wire"][:, 1].max() + 0.3)]
                        if len(Q) and np.any(np.linalg.norm(Q[:, None, 1:3] - ch["wire"][None], axis=2) <
                                             self.R + self.c["margin"] + 0.02):
                            continue
                    if len(H["bars"]):
                        Cc, T, N, HL, TH, _ = H["B"]
                        if np.any(obb_dist(ch["wire"], Cc, T, N, HL, TH) < 0.06):
                            continue
                    res.append((tau1, ch, S, p_next, v_next, cost))
        return res

    # ---------------------------------------------------------- final gift box
    def place_box(self, node, bars, paths, chutes, H):
        bx = self.cfg["box"]
        p, v = node.p, node.v
        if v[1] > -1.5 or abs(v[0]) > 1.4 * abs(v[1]):
            return None
        last_path = paths[0] if paths else np.zeros((0, 3))
        for hw in bx["half_width"]:
            for shift in (0.0, -0.06, 0.06):
                cx = p[0] + shift
                floor = p[1] - self.R
                top = floor + bx["height"]
                inner_l, inner_r = cx - hw, cx + hw
                if inner_l > p[0] - self.R - 0.03 or inner_r < p[0] + self.R + 0.03:
                    continue
                # path below the box top must be inside the opening
                below = last_path[last_path[:, 2] < top + self.R]
                if len(below) and (np.any(below[:, 1] - self.R < inner_l + 0.025) or
                                   np.any(below[:, 1] + self.R > inner_r - 0.025)):
                    continue
                wall = 0.035
                walls = [Bar(c=np.array([cx, floor - wall / 2]), t=np.array([1.0, 0]), n=np.array([0, 1.0]),
                             hl=hw + wall, th=wall, pitch=0, t_hit=node.t, contact=p - np.array([0, self.R]), kind="box"),
                         Bar(c=np.array([inner_l - wall / 2, floor + bx["height"] / 2]), t=np.array([0, 1.0]),
                             n=np.array([1.0, 0]), hl=bx["height"] / 2, th=wall, pitch=0, t_hit=-9, contact=p,
                             kind="boxwall"),
                         Bar(c=np.array([inner_r + wall / 2, floor + bx["height"] / 2]), t=np.array([0, 1.0]),
                             n=np.array([-1.0, 0]), hl=bx["height"] / 2, th=wall, pitch=0, t_hit=-9, contact=p,
                             kind="boxwall")]
                H2 = self.hist_arrays(bars, paths[1:], chutes)
                ok = all(self.bar_clear(w_, H2) for w_ in walls[1:])
                if not ok:
                    continue
                settle = self.settle(p, v, node.w, node.a, node.t, floor, inner_l, inner_r)
                box = walls[0]
                box.extra = dict(hw=hw, cx=cx, floor=floor, height=bx["height"], wall=wall, walls=walls[1:])
                seg = Seg("settle", node.t, settle[-1, 0], samples=settle)
                return box, seg, settle
        return None

    def settle(self, p, v, w, a, t, floor, xl, xr, seconds=2.6):
        """Ball inside the gift box: floor + two walls, same bounce law, soft liner (lower restitution)."""
        e = self.cfg["box"]["restitution"]
        dt = 1 / 4000
        p, v = p.copy(), v.copy()
        n = np.array([0, 1.0])
        v, w = bounce(v, w, n, e, self.mu, self.k, self.R)
        rows, hits = [], [(t, float(-self.cfg["box"]["restitution"]))]
        steps = int(seconds / dt)
        for s in range(steps):
            v = v + self.g * dt
            p = p + v * dt
            a += w * dt
            on_floor = p[1] - self.R <= floor + 1e-4
            if p[1] - self.R < floor and v[1] < 0:
                p[1] = floor + self.R
                if v[1] < -0.12:
                    hits.append((t + s * dt, float(-v[1])))
                    v, w = bounce(v, w, n, e, self.mu, self.k, self.R)
                else:
                    v[1] = 0.0
                    # rolling with a little resistance
                    w = -v[0] / self.R
                    v[0] -= np.sign(v[0]) * min(abs(v[0]), 0.35 * dt)
            for wx, nn in ((xl, np.array([1.0, 0])), (xr, np.array([-1.0, 0]))):
                if (p[0] - wx) * nn[0] < self.R and v @ nn < 0:
                    p[0] = wx + nn[0] * self.R
                    hits.append((t + s * dt, float(abs(v[0]))))
                    v, w = bounce(v, w, nn, e, self.mu, self.k, self.R)
            if on_floor and abs(v[1]) < 1e-6:
                w = -v[0] / self.R
            if s % 8 == 0:
                rows.append((t + s * dt, p[0], p[1], a))
        self.box_hits = hits
        return np.array(rows)

    # ---------------------------------------------------------- result
    def collect(self, best):
        chain = []
        n = best
        while n is not None:
            chain.append(n)
            n = n.parent
        chain.reverse()
        bars, segs, chutes, hit_bars = [], [], [], []
        for n in chain[1:]:
            if not any(b is n.bar for b in bars):
                bars.append(n.bar)
            hit_bars.append(n.bar)
            segs.append(n.seg)
            if n.chute is not None:
                chutes.append(n.chute)
        # expand chute segments into sampled ones (flight -> wire -> flight)
        out = []
        for s in segs:
            if s.kind != "chute":
                out.append(s)
                continue
            ch, tau1 = s.extra["ch"], s.extra["tau1"]
            f1 = Seg("flight", s.t0, s.t0 + tau1, s.extra["p0"], s.extra["v_out"], s.extra["w_out"], s.extra["a0"])
            a1 = f1.angle(f1.t1)
            smp = ch["samples"].copy()
            smp[:, 3] += a1
            mid = Seg("chute", ch["t0"], ch["t1"], samples=smp, extra=dict(ch=ch))
            f2 = Seg("flight", ch["t1"], s.t1, ch["pe"], ch["ve"], ch["spin"], smp[-1, 3])
            out += [f1, mid, f2]
        t0 = self.notes[0][0]
        v0 = np.array(self.cfg["start_velocity"], float)
        pre = Seg("flight", t0, t0, np.zeros(2), v0, 0.0, 0.0)
        run = Run(self, bars, out, chutes, pre, best.cost)
        run.hit_list = [(self.notes[k][0], self.notes[k][1], self.kinds[k], next(j for j, b in enumerate(bars) if b is hb))
                        for k, hb in enumerate(hit_bars)]
        return run


class Run:
    def __init__(self, pl: Planner, bars, segs, chutes, pre, cost):
        self.pl, self.bars, self.segs, self.chutes, self.pre, self.cost = pl, bars, segs, chutes, pre, cost
        self.R = pl.R
        self.notes = pl.notes
        self.loop_len = pl.loop_len
        self.t_first = pl.notes[0][0]
        self.t_last = pl.notes[-1][0]
        self.box = bars[-1]
        self.box_hits = getattr(pl, "box_hits", [])
        self.seg_t0 = np.array([s.t0 for s in segs])

    def state(self, t):
        """ball centre (2D) and spin angle at time t (t < first hit -> extrapolated incoming flight)."""
        if t <= self.t_first:
            p = self.pre.pos(t)  # p0 + v0 (t - t0) - g/2 (t-t0)^2  (t - t0 < 0 -> backwards in time)
            return p, -0.0 + 0.0 * t
        k = int(np.searchsorted(self.seg_t0, t, side="right") - 1)
        k = max(0, min(k, len(self.segs) - 1))
        s = self.segs[k]
        if t > s.t1 and k == len(self.segs) - 1:
            t = s.t1
        return s.pos(t), s.angle(t)

    def hits(self):
        """(time, midi, kind melody|fill, bar index) for every contact that plays a note."""
        return self.hit_list


# ----------------------------------------------------------------------------- independent verification
def outline(b: Bar, k=6):
    u = np.linspace(-b.hl, b.hl, k)
    pts = []
    for s in (-0.5, 0.5):
        pts.append(b.c[None] + u[:, None] * b.t[None] + s * b.th * b.n[None])
    return np.vstack(pts)


def verify(run: Run, dt=1 / 2000):
    """Fixed-step simulation from the start state against ALL bars (no knowledge of the plan except where
    the wire chutes are). Returns report: hit list, max timing error, unexpected contacts."""
    pl = run.pl
    R, e, mu, k = pl.R, pl.e, pl.mu, pl.k
    bars = [b for b in run.bars if b.kind == "bar"]
    C, T, N, HL, TH, _ = pl.bar_arrays(bars)
    t = run.t_first - 0.25
    p = run.pre.pos(t)
    v = run.pre.v0 - pl.g * (run.t_first - t)
    w = 0.0
    chute_t = {round(ch["t0"], 5): ch for ch in run.chutes}
    chute_starts = sorted(ch["t0"] for ch in run.chutes)
    hits, unexpected = [], []
    cooldown = np.zeros(len(bars))
    t_end = run.t_last - 1e-3
    ci = 0
    while t < t_end:
        if ci < len(chute_starts) and t >= chute_starts[ci] - dt / 2:
            ch = run.chutes[[round(c_["t0"], 5) for c_ in run.chutes].index(round(chute_starts[ci], 5))]
            err = float(np.linalg.norm(p - ch["samples"][0, 1:3]))
            hits.append(("chute", t, err))
            t, p, v, w = ch["t1"], ch["pe"].copy(), ch["ve"].copy(), ch["spin"]
            ci += 1
            continue
        def closest(pp):
            d = pp[None, :] - C
            qx = np.clip(np.einsum("ij,ij->i", d, T), -HL, HL)
            qy = np.clip(np.einsum("ij,ij->i", d, N), -TH / 2, TH / 2)
            cp = C + qx[:, None] * T + qy[:, None] * N
            return cp, np.linalg.norm(pp[None] - cp, axis=1)

        p1 = p + v * dt + 0.5 * pl.g * dt * dt          # exact ballistic step
        v1 = v + pl.g * dt
        cp, dist = closest(p1)
        j = int(np.argmin(dist))
        if dist[j] < R and t + dt > cooldown[j]:
            lo, hi = 0.0, dt                              # bisection for the exact moment of contact
            for _ in range(40):
                mid = 0.5 * (lo + hi)
                pm = p + v * mid + 0.5 * pl.g * mid * mid
                if np.linalg.norm(pm - closest(pm)[0][j]) < R:
                    hi = mid
                else:
                    lo = mid
            tc = lo
            p = p + v * tc + 0.5 * pl.g * tc * tc
            v = v + pl.g * tc
            cpj = closest(p)[0][j]
            nrm = (p - cpj) / max(np.linalg.norm(p - cpj), 1e-12)
            t += tc
            if v @ nrm < 0:
                v, w = bounce(v, w, nrm, e, mu, k, R)
                hits.append(("bar", t, j))
                cooldown[j] = t + 0.03
            continue
        p, v, t = p1, v1, t + dt
    exp = [(h[0], h[3]) for h in run.hit_list if run.bars[h[3]].kind == "bar"]
    expected = [e_[0] for e_ in exp]
    got = [h[1] for h in hits if h[0] == "bar"]
    got_idx = [h[2] for h in hits if h[0] == "bar"]
    order_ok = got_idx == [e_[1] for e_ in exp][:len(got_idx)] and len(got_idx) == len(exp)
    n = min(len(expected), len(got))
    errs = [abs(a - b) for a, b in zip(expected[:n], got[:n])]
    worst = sorted(range(n), key=lambda q: -errs[q])[:5]
    return dict(expected_hits=len(expected), simulated_hits=len(got), order_ok=order_ok,
                max_time_err_ms=1000 * max(errs) if errs else None,
                chute_entry_err=[h[2] for h in hits if h[0] == "chute"],
                worst=[(q, round(expected[q], 3), round(got[q], 3)) for q in worst],
                errs_ms=[round(1000 * e_, 2) for e_ in errs])
