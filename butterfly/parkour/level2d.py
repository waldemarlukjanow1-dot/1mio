"""2D ball parkour "DOMINO DROP TOWER" - real rigid-body physics (pymunk).

World: pixels, x 0..1080, y DOWN (gravity +y). The level is a tall tower; the camera
scrolls down with the action.

Story: ball A shoots down a zig-zag of ramps (a swinging hammer misses it by a hair),
drops through a funnel + chute onto a shelf of dominoes -> the cascade runs across
the shelf -> the last domino knocks ball B off the edge -> B races down a ramp, takes
a ski jump over a pit and lands in the golden cup.
"""
from __future__ import annotations

import math

import pymunk

G = 1800.0
FPS, SUB = 60, 8
W = 1080

STATIC_SEGS = {
    # name: (a, b, radius)
    "r1_back": ((95, 180), (95, 335), 7),
    "r1": ((110, 330), (700, 570), 7),
    "r2_wall": ((1000, 430), (1000, 690), 7),
    "r2": ((995, 690), (400, 940), 7),
    "funnel_l": ((60, 1010), (190, 1140), 7),
    "funnel_r": ((420, 1000), (262, 1140), 7),
    "chute_l": ((190, 1140), (190, 1590), 7),
    "chute_r": ((262, 1140), (262, 1520), 7),
    "chute_floor": ((190, 1590), (300, 1700), 7),
    "shelf": ((290, 1708), (1000, 1708), 8),
    "shelf_l": ((150, 1560), (150, 1712), 8),
    "r4_wall": ((1060, 1780), (1060, 1980), 7),
    "r4": ((1050, 1960), (900, 2090), 7),
}


def _kicker_arc(start=(720, 2250), slope_deg=42.3, launch_deg=62.0, radius=190.0, n=12):
    """Smooth ski-jump: circular arc tangent to r4 (going down-left) that turns up to the launch angle."""
    a0 = math.radians(180 + slope_deg - 180)       # tangent direction angle of r4 (pointing down-left) in screen coords
    # direction of travel along r4 (down-left): (-cos, +sin)
    d0 = (-math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg)))
    # centre of the arc lies above the track (to the upper-left of the travel direction's normal)
    nx, ny = d0[1], -d0[0]                         # rotate travel dir by -90 deg -> up side
    if ny > 0:
        nx, ny = -nx, -ny
    cx, cy = start[0] + nx * radius, start[1] + ny * radius
    ang0 = math.atan2(start[1] - cy, start[0] - cx)
    total = math.radians(slope_deg + launch_deg)
    pts = [start]
    for k in range(1, n + 1):
        a = ang0 + total * k / n * (1 if (d0[0] * -(start[1] - cy) + d0[1] * (start[0] - cx)) > 0 else -1)
        pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return {f"kick{k}": (pts[k], pts[k + 1], 7) for k in range(n)}


_R4 = STATIC_SEGS["r4"]
STATIC_SEGS.update(_kicker_arc(start=_R4[1],
                               slope_deg=math.degrees(math.atan2(_R4[1][1] - _R4[0][1], _R4[0][0] - _R4[1][0])),
                               launch_deg=66.0, radius=160.0))

DOMINO_X = [340 + k * 52 for k in range(12)]     # 12 dominoes, cascade runs left -> right
DOMINO_W, DOMINO_H = 18, 112
SHELF_Y = 1708
B_X = 340 + 11 * 52 + 70                          # ball B waits right after the last domino
BALL_R = 26


def build(params):
    """Create the pymunk space. params tune the start (search) - see search()."""
    sp = pymunk.Space()
    sp.gravity = (0, G)
    sp.iterations = 30
    shapes = {}
    for name, (a, b, r) in STATIC_SEGS.items():
        s = pymunk.Segment(sp.static_body, a, b, r)
        s.friction, s.elasticity = 0.6, 0.35
        s.collision_type = 1
        sp.add(s)
        shapes[name] = s
    # goal cup, placed on the real flight path (see design_cup)
    cx, cy = params["cup"]
    half, depth = 82, 150
    for nm, (p, q, r) in {"cup_l": ((cx - half, cy), (cx - half, cy + depth), 8),
                          "cup_r": ((cx + half, cy), (cx + half, cy + depth), 8),
                          "cup_floor": ((cx - half, cy + depth), (cx + half, cy + depth), 8)}.items():
        s = pymunk.Segment(sp.static_body, p, q, r)
        s.friction, s.elasticity = 0.8, 0.15
        s.collision_type = 5
        sp.add(s)
        shapes[nm] = s
    # balls
    def ball(pos, vel, mass=3.0):
        bd = pymunk.Body(mass, pymunk.moment_for_circle(mass, 0, BALL_R))
        bd.position, bd.velocity = pos, vel
        sh = pymunk.Circle(bd, BALL_R)
        sh.friction, sh.elasticity = 0.7, 0.3
        sh.collision_type = 2
        sp.add(bd, sh)
        return bd
    A = ball(params["a_pos"], params["a_vel"])
    B = ball((B_X, SHELF_Y - 8 - BALL_R - 0.5), (0, 0), mass=2.0)
    # dominoes
    doms = []
    for x in DOMINO_X:
        m = 0.9
        bd = pymunk.Body(m, pymunk.moment_for_box(m, (DOMINO_W, DOMINO_H)))
        bd.position = (x, SHELF_Y - 8 - DOMINO_H / 2 - 0.2)
        sh = pymunk.Poly.create_box(bd, (DOMINO_W, DOMINO_H), radius=1.5)
        sh.friction, sh.elasticity = 0.55, 0.05
        sh.collision_type = 3
        sp.add(bd, sh)
        doms.append(bd)
    # swinging hammer (kinematic): pivot above r1, swings across the ramp, phase tuned for a near miss
    hammer = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
    hammer.position = params["hammer_pivot"]
    hs = pymunk.Poly(hammer, [(-26, 250), (26, 250), (26, 300), (-26, 300)], radius=3)
    rod = pymunk.Segment(hammer, (0, 0), (0, 250), 5)
    sp.add(hammer)
    for s in (hs, rod):
        s.friction, s.elasticity = 0.5, 0.5
        s.collision_type = 4
        sp.add(s)
    return sp, A, B, doms, hammer


def hammer_angle(t, phase):
    return 0.95 * math.sin(2.2 * t + phase)


def simulate(params, seconds=15.5, record=True):
    sp, A, B, doms, hammer = build(params)
    events = []

    def post(arb, space, data):
        if arb.is_first_contact:
            imp = arb.total_impulse.length
            if imp > 30:
                kinds = tuple(sorted(s.collision_type for s in arb.shapes))
                p = arb.contact_point_set.points[0].point_a if arb.contact_point_set.points else (0, 0)
                events.append((sim_t[0], kinds, imp, (p[0], p[1])))
    sp.on_collision(post_solve=post)
    sim_t = [0.0]
    frames = []
    dt = 1.0 / (FPS * SUB)
    hit_hammer = [False]
    for fi in range(int(seconds * FPS)):
        for _ in range(SUB):
            t = sim_t[0]
            ang = hammer_angle(t, params["hammer_phase"])
            hammer.angle = ang
            hammer.angular_velocity = 0.95 * 2.2 * math.cos(2.2 * t + params["hammer_phase"])
            sp.step(dt)
            sim_t[0] += dt
        if record:
            frames.append({
                "A": (A.position.x, A.position.y, A.angle, A.velocity.length),
                "B": (B.position.x, B.position.y, B.angle, B.velocity.length),
                "doms": [(d.position.x, d.position.y, d.angle) for d in doms],
                "hammer": hammer.angle,
            })
    return {"frames": frames, "events": events, "A": A, "B": B, "doms": doms}


def design_cup(params, cup_top=2560.0):
    """Simulate without a cup, find where B's descending flight crosses cup_top -> centre the cup there."""
    p = dict(params, cup=(-3000, 9000))
    r = simulate(p, seconds=13)
    prev = None
    for k, f in enumerate(r["frames"]):
        x, y = f["B"][0], f["B"][1]
        if prev and prev[1] < cup_top <= y and k / FPS > 8:
            px, py = prev
            u = (cup_top - py) / (y - py)
            return (px + (x - px) * u, cup_top), k / FPS
        prev = (x, y)
    return None, None
