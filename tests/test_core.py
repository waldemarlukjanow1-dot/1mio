"""Fast checks (no video encoding): python3 -m unittest discover -s tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from butterfly.config import load_config  # noqa: E402
from butterfly.physics import build_arena, simulate  # noqa: E402

SPAWN = (0.4577, -0.3458)  # chosen by the director for neon_trails seed 7


class Core(unittest.TestCase):
    def test_deterministic(self):
        cfg = load_config("neon_trails")
        a = build_arena(cfg["arena"])
        r1 = simulate(cfg, a, SPAWN, record=False)
        r2 = simulate(cfg, a, SPAWN, record=False)
        self.assertEqual(r1.deaths, r2.deaths)
        self.assertEqual(r1.escape_time, r2.escape_time)

    def test_preview_has_same_story(self):
        full = load_config("neon_trails")
        prev = load_config("neon_trails", {"video": {"fps": 30, "substeps": 16}})
        a = build_arena(full["arena"])
        self.assertEqual(simulate(full, a, SPAWN, record=False).deaths,
                         simulate(prev, a, SPAWN, record=False).deaths)

    def test_dna_arc(self):
        cfg = load_config("frost_bite")                  # spawn chosen by the director, seed 77
        r = simulate(cfg, build_arena(cfg["arena"]), (0.1811, -0.4909), record=False)
        start = r.start_time(cfg)
        hits = [e[1] for e in r.events if e[0] in ("bounce", "death")]
        self.assertAlmostEqual(start, hits[2] - 0.15, places=6)   # cut-in right before hit #3
        length = r.escape_time - start + cfg["video"]["tail_after_escape"]
        self.assertTrue(32 <= length <= 38)              # user target length
        self.assertGreaterEqual(len(r.deaths), 7)

    def test_alternating_spikes(self):
        a = build_arena(load_config("crystal_duo")["arena"])
        tips = {round((p1[0] ** 2 + p1[1] ** 2) ** 0.5, 3) for _, _, p1, _, _ in a.spikes}
        self.assertEqual(tips, {0.835, 0.885})
        self.assertAlmostEqual(a.spike_tip, 0.835)       # kill radius uses the longest spike

    def test_trail_never_bridges_death_to_spawn(self):
        cfg = load_config("neon_trails")
        r = simulate(cfg, build_arena(cfg["arena"]), SPAWN, max_time=5)
        for f in r.frames:
            ids = [p[0] for p in f["path"]]
            self.assertEqual(ids, sorted(ids))           # ball ids only increase inside a frame

    def test_spikes_skip_gaps(self):
        cfg = load_config("rainbow_ring")
        a = build_arena(cfg["arena"])
        for ang, *_ in a.spikes:
            self.assertFalse(a.in_gap(ang))
        self.assertEqual(len(a.spikes), 33)              # 36 slots - one 28 deg gap (ref v3: 33)


if __name__ == "__main__":
    unittest.main()
