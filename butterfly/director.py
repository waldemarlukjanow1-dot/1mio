"""The "director": searches spawn points until the emergent story matches the
dramatic arc measured in the references.

Reference arc (death times in seconds):
  v1: 0.83 1.77 4.30 7.27 9.90 14.07 19.73 25.87 32.3 39.4 | escape ~41.0
  v2: 0.90 2.17 3.93 7.00 13.47 19.97 26.83 34.40 ...        (clip ends 42.9)
  v3: 0.67 1.87 5.07 9.90 16.37 23.07 30.60 38.87           | escape ~46.8
  -> 1st death < 1 s (hook), lifetimes grow ~1 s -> ~7 s, 8-10 deaths,
     escape at 40-47 s, then a short finale.

The physics is deterministic, so we can't "animate" this arc; we search the
spawn point (the only free input) and keep the candidate whose emergent
timeline scores best. Same seed -> same video.
"""
from __future__ import annotations

import random

from .physics import build_arena, simulate

# mean lifetime ramp of the references (s) used as the soft target
REF_RAMP = [0.80, 1.10, 2.60, 3.60, 4.90, 6.30, 6.60, 7.00, 7.30, 7.30, 7.30, 7.30]


def _spearman(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    order = sorted(range(n), key=lambda i: xs[i])
    rank = [0] * n
    for r, i in enumerate(order):
        rank[i] = r
    d2 = sum((rank[i] - i) ** 2 for i in range(n))
    return 1 - 6 * d2 / (n * (n * n - 1))


def evaluate(cfg: dict, res) -> tuple[float, list[str]]:
    d = cfg["director"]
    why = []
    if res.aborted:
        return -1e9, [res.aborted]
    if not res.deaths:
        return -1e9, ["no deaths"]
    lt = res.lifetimes
    if not (d["first_death"][0] <= lt[0] <= d["first_death"][1]):
        why.append(f"first death {lt[0]:.2f}s")
    if res.escape_time is None:
        why.append("no escape")
    elif not (d["escape_time"][0] <= res.escape_time <= d["escape_time"][1]):
        why.append(f"escape {res.escape_time:.1f}s")
    vid_len = None
    if res.escape_time is not None and d.get("length"):
        vid_len = res.escape_time - res.start_time(cfg) + cfg["video"]["tail_after_escape"]
        if cfg["video"].get("loop_restart"):
            vid_len += res.start_time(cfg)       # the loop head replays the cut-in part
        if not (d["length"][0] <= vid_len <= d["length"][1]):
            why.append(f"length {vid_len:.1f}s")
    if len(res.deaths) < d["min_deaths"]:
        why.append(f"{len(res.deaths)} deaths")
    last = (res.escape_time or 0) - (res.deaths[-1] if res.deaths else 0)
    if max(lt + [last]) > d["max_lifetime"]:
        why.append(f"lifetime {max(lt + [last]):.1f}s")
    if res.bounces < d["min_bounces"]:
        why.append(f"{res.bounces} bounces")
    score = 0.0
    if vid_len is not None and d.get("target_length"):
        score -= abs(vid_len - d["target_length"]) * 0.6
    elif res.escape_time:
        score -= abs(res.escape_time - d["target_escape"]) * 0.6
    ramp = d.get("ramp", REF_RAMP)
    ramp_err = sum(abs(a - b) for a, b in zip(lt, ramp)) / max(1, min(len(lt), len(ramp)))
    score -= ramp_err * 2.0
    score += _spearman(lt) * 6.0
    score += min(len(res.deaths), 10) * 0.8      # completing the colour cycle is a payoff
    score += min(res.bounces, 120) * 0.03
    score += min(res.near_misses, 4) * d.get("near_miss_weight", 0.0)  # "so close!" moments
    if why:
        score -= 1000 + 100 * len(why)
    return score, why


def direct(cfg: dict, verbose: bool = True):
    """Return (best_sim_result, report_dict)."""
    d = cfg["director"]
    arena = build_arena(cfg["arena"])
    rng = random.Random(d["seed"])
    fixed = d.get("spawn")
    cands = [tuple(fixed)] if fixed else [
        (round(rng.uniform(*d["spawn_x"]), 4), round(rng.uniform(*d["spawn_y"]), 4))
        for _ in range(int(d["candidates"]))]
    best = None
    tried = 0
    for sp in cands:
        tried += 1
        res = simulate(cfg, arena, sp, record=False)
        score, why = evaluate(cfg, res)
        if best is None or score > best[0]:
            best = (score, sp, why)
            if verbose:
                lt = " ".join(f"{x:.1f}" for x in res.lifetimes)
                print(f"  [{tried:3d}] spawn={sp} score={score:8.2f} escape={res.escape_time and round(res.escape_time,1)} near={res.near_misses} "
                      f"deaths={len(res.deaths)} bounces={res.bounces} life=[{lt}] {'; '.join(why)}")
        # good enough -> stop early
        if not why and score > d.get("accept_score", 1e9):
            break
    score, sp, why = best
    res = simulate(cfg, arena, sp, record=True)
    report = {
        "spawn": sp, "score": round(score, 3), "warnings": why,
        "escape_time": res.escape_time, "deaths": [round(t, 3) for t in res.deaths],
        "lifetimes": [round(t, 3) for t in res.lifetimes], "bounces": res.bounces,
        "near_misses": res.near_misses,
        "start_time": round(res.start_time(cfg), 3),
        "candidates_tried": tried,
    }
    return res, arena, report
