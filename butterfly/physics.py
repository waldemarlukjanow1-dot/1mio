"""Deterministic physics of the "butterfly effect" arena.

Rules (reverse-engineered from the references):
  * One live ball at a time. It starts at rest at the spawn point and falls.
  * Touching a spike (or the ring band) kills it: it freezes in place as a
    grey "corpse", bursts into particles, and the next ball spawns at the
    SAME spawn point in the SAME frame.
  * Corpses are static, solid obstacles. Live balls bounce off them
    elastically. Corpses lying on spikes therefore become safe platforms,
    so every death changes the future -> the butterfly effect.
  * Only ball #1 is offset sideways (half a ball radius). That tiny
    asymmetry is what makes ball #2 glance off corpse #1 instead of
    bouncing vertically forever.
  * A ball whose centre leaves the ring through a gap has escaped -> finale.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Arena:
    band_inner: float
    band_outer: float
    spike_tip: float
    gaps: list            # [(centre_deg, width_deg)]
    spikes: list          # [(angle_deg, (x0,y0),(x1,y1),(x2,y2), slot_index)]
    slot_deg: float

    def in_gap(self, ang_deg: float, margin: float = 0.0) -> bool:
        for c, w in self.gaps:
            d = (ang_deg - c + 180.0) % 360.0 - 180.0
            if abs(d) < w / 2.0 + margin:
                return True
        return False

    def solid_arcs(self):
        """Solid ring arcs as (start_deg, end_deg) with end > start, clockwise."""
        if not self.gaps:
            return [(0.0, 360.0)]
        g = sorted(((c - w / 2.0) % 360.0, w) for c, w in self.gaps)
        arcs = []
        for i, (s, w) in enumerate(g):
            start = s + w
            nxt = g[(i + 1) % len(g)][0] + (360.0 if i + 1 == len(g) else 0.0)
            if nxt - start > 1e-6:
                arcs.append((start, nxt))
        return arcs


def build_arena(a: dict) -> Arena:
    slots = int(a["slots"])
    slot_deg = 360.0 / slots
    gaps = [(float(c), float(w)) for c, w in a.get("gaps", [])]
    alt = a.get("spike_tip_alt")
    arena = Arena(a["band_inner"], a["band_outer"], min(a["spike_tip"], alt or 9.0), gaps, [], slot_deg)
    half = slot_deg * a["spike_base_frac"] / 2.0
    for k in range(slots):
        ang = k * slot_deg + a.get("slot_phase", 0.0)
        # a spike exists only if its whole base lies on solid ring
        if arena.in_gap(ang, margin=half):
            continue
        r0 = a["band_inner"] + 0.004  # base tucked slightly into the band (no hairline seam)
        p0 = (r0 * math.cos(math.radians(ang - half)), r0 * math.sin(math.radians(ang - half)))
        tip = alt if (alt and k % 2) else a["spike_tip"]
        p1 = (tip * math.cos(math.radians(ang)), tip * math.sin(math.radians(ang)))
        p2 = (r0 * math.cos(math.radians(ang + half)), r0 * math.sin(math.radians(ang + half)))
        arena.spikes.append((ang % 360.0, p0, p1, p2, k))
    return arena


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy)


def _point_in_tri(px, py, a, b, c):
    def s(p1, p2):
        return (px - p2[0]) * (p1[1] - p2[1]) - (p1[0] - p2[0]) * (py - p2[1])
    d1, d2, d3 = s(a, b), s(b, c), s(c, a)
    neg = d1 < 0 or d2 < 0 or d3 < 0
    pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (neg and pos)


@dataclass
class SimResult:
    fps: int
    frames: list = field(default_factory=list)   # per frame: dict(ball, idx, path=[(idx,x,y)..])
    events: list = field(default_factory=list)   # (kind, t, ball_idx, x, y, extra)
    corpses: list = field(default_factory=list)  # (x, y, ball_idx, t_death)
    spawn: tuple = (0.0, 0.0)
    escape_time: float | None = None
    escape_frame: int | None = None
    deaths: list = field(default_factory=list)   # death times
    bounces: int = 0
    aborted: str | None = None
    near_misses: int = 0   # balls that reached a gap mouth but still died (tension moments)

    def start_time(self, cfg: dict) -> float:
        """Video cut-in: just before collision #(start_after_hits+1)."""
        v = cfg["video"]
        k = int(v.get("start_after_hits", 0))
        if k <= 0:
            return 0.0
        hits = [e[1] for e in self.events if e[0] in ("bounce", "death")]
        if len(hits) <= k:
            return 0.0
        return max(0.0, hits[k] - float(v.get("start_lead", 0.15)))

    @property
    def lifetimes(self):
        t0, out = 0.0, []
        for t in self.deaths:
            out.append(t - t0)
            t0 = t
        return out


def simulate(cfg: dict, arena: Arena, spawn: tuple, max_time: float | None = None,
             record: bool = True) -> SimResult:
    ph, vid = cfg["physics"], cfg["video"]
    fps, sub = int(vid["fps"]), int(vid["substeps"])
    dt = 1.0 / (fps * sub)
    ts = float(ph.get("time_scale", 1.0))   # >1 = whole simulation plays faster (same paths)
    g, rb, e = ph["gravity"] * ts * ts, ph["ball_radius"], ph["restitution"]
    vmax = ph["max_speed"] * ts
    max_time = max_time or vid["max_duration"]
    tail = vid["tail_after_escape"]

    res = SimResult(fps=fps, spawn=spawn)
    corpses: list = []
    idx = 0
    x = spawn[0] + ph["first_ball_offset"] * rb
    y = spawn[1]
    vx = vy = 0.0
    hold = ph["start_hold"] / ts
    alive = True
    escaped = False
    dead_wait = 0.0
    t = 0.0
    kill_r = arena.spike_tip - rb          # beyond this radius the ball may touch a spike
    tail_r = arena.band_outer + 3 * rb      # escape confirmed here
    n_frames_max = int(max_time * fps)
    bounce_cool = 0.0
    near = False
    for fi in range(n_frames_max):
        path = []
        for _ in range(sub):
            t += dt
            if not alive:
                dead_wait -= dt
                if dead_wait <= 0 and not escaped:
                    idx += 1
                    x, y, vx, vy = spawn[0], spawn[1], 0.0, 0.0
                    alive = True
                    res.events.append(("spawn", t, idx, x, y, None))
                    for cx, cy, *_ in corpses:
                        if math.hypot(x - cx, y - cy) < 2 * rb:
                            res.aborted = "spawn_blocked"
                continue
            if hold > 0:
                hold -= dt
                path.append((idx, x, y))
                continue
            vy += g * dt
            sp = math.hypot(vx, vy)
            if sp > vmax:
                vx, vy = vx / sp * vmax, vy / sp * vmax
            x += vx * dt
            y += vy * dt
            bounce_cool -= dt
            # corpses (static, elastic)
            for cx, cy, *_ in corpses:
                dx, dy = x - cx, y - cy
                d = math.hypot(dx, dy)
                if d < 2 * rb and d > 1e-9:
                    nx, ny = dx / d, dy / d
                    x, y = cx + nx * 2 * rb, cy + ny * 2 * rb
                    vn = vx * nx + vy * ny
                    if vn < 0:
                        vx -= (1 + e) * vn * nx
                        vy -= (1 + e) * vn * ny
                        if bounce_cool <= 0 and -vn > 0.25:
                            res.events.append(("bounce", t, idx, x, y, -vn))
                            res.bounces += 1
                            bounce_cool = 0.04
            path.append((idx, x, y))
            r = math.hypot(x, y)
            if not near and r > arena.spike_tip - 0.03 and arena.in_gap(math.degrees(math.atan2(y, x)) % 360.0):
                near = True
            if escaped:
                continue
            if r > tail_r:
                escaped = True
                res.escape_time = t
                res.escape_frame = fi
                res.events.append(("escape", t, idx, x, y, None))
                continue
            if r > kill_r and _hits_ring(arena, x, y, r, rb):
                alive = False
                corpses.append((x, y, idx, t))
                res.deaths.append(t)
                res.events.append(("death", t, idx, x, y, None))
                if near:
                    res.near_misses += 1
                    res.events.append(("near_miss", t, idx, x, y, None))
                near = False
                dead_wait = ph["respawn_delay"]
                if dead_wait <= 0:
                    dead_wait = 1e-9
        if record:
            res.frames.append({"ball": (x, y) if (alive or escaped) else None,
                               "idx": idx, "path": path, "alive": alive and not escaped})
        if res.aborted:
            break
        if escaped and t > res.escape_time + tail:
            break
    res.corpses = corpses
    return res


def _hits_ring(arena: Arena, x, y, r, rb) -> bool:
    ang = math.degrees(math.atan2(y, x)) % 360.0
    # spikes near this angle
    for sang, p0, p1, p2, _ in arena.spikes:
        d = (ang - sang + 180.0) % 360.0 - 180.0
        if abs(d) > arena.slot_deg * 2.5:
            continue
        if _point_in_tri(x, y, p0, p1, p2):
            return True
        if min(_seg_dist(x, y, *p0, *p1), _seg_dist(x, y, *p1, *p2)) < rb:
            return True
    # ring band (annular sector) incl. its end caps at the gaps
    if r + rb > arena.band_inner and r - rb < arena.band_outer:
        ang_margin = math.degrees(math.asin(min(1.0, rb / max(r, 1e-6))))
        if not arena.in_gap(ang, margin=-ang_margin):
            # centre angle on solid ring, or close enough to an end cap
            if not arena.in_gap(ang):
                return True
            for c, w in arena.gaps:
                for edge in (c - w / 2.0, c + w / 2.0):
                    ex, ey = math.cos(math.radians(edge)), math.sin(math.radians(edge))
                    if _seg_dist(x, y, ex * arena.band_inner, ey * arena.band_inner,
                                 ex * arena.band_outer, ey * arena.band_outer) < rb:
                        return True
    return False
