"""Central configuration.

DEFAULTS holds the "visual DNA" measured from the three reference videos
(see docs/VISUAL_DNA.md for how each number was measured). All geometry is
in normalised arena units: the ring's OUTER edge has radius 1.0, the arena
centre is (0, 0), +y points DOWN (screen convention), angles are degrees
measured clockwise from 3 o'clock (because y points down).

Presets in presets/*.json only override what differs from these defaults.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS: dict = {
    "video": {
        "width": 1080,
        "height": 1920,
        "fps": 60,
        "substeps": 8,               # physics steps per video frame (480 Hz at 60 fps)
        "ring_diameter_frac": 0.885,  # outer ring diameter / frame width (measured 0.884 .. 0.899)
        "center_y_frac": 0.5,         # ring centre exactly at frame centre (measured 511/1024)
        "tail_after_escape": 1.6,     # seconds shown after the escape (ref: 0.9 .. 1.4 s)
        "start_after_hits": 2,        # video starts right before collision #3 (bounce or death) -> instantly in the action
        "start_lead": 0.15,           # s before that 3rd hit (rizz_toxic_s66 at 0:03 = the requested start)
        "max_duration": 68.0,
        "crf": 17,
        "preset": "medium",
    },
    "physics": {
        "gravity": 3.37,             # R/s^2   (measured 850 px/s^2 at R = 252 px)
        "ball_radius": 0.050,        # R       (measured 0.048 .. 0.057)
        "restitution": 1.0,          # ball <-> corpse; refs conserve energy (+ tiny gain)
        "max_speed": 3.6,            # R/s     (measured peak 3.0 .. 3.4)
        "first_ball_offset": 0.5,    # x-offset of ball #1 in ball radii (the butterfly seed)
        "start_hold": 0.10,          # s, ball #1 hangs still before release (refs: 0.1 s; start is cut anyway)
        "respawn_delay": 0.0,        # s, next ball appears in the same frame as the death
    },
    "arena": {
        "band_outer": 1.0,
        "band_inner": 0.958,         # band thickness 0.04 R (measured 0.032 .. 0.045)
        "spike_tip": 0.857,          # spike tips at 0.857 R (measured 216/252)
        "slots": 36,                 # one spike every 10 degrees (measured)
        "slot_phase": 0.0,           # rotate the spike grid (degrees)
        "spike_base_frac": 0.82,     # spike base width / slot width
        "spike_tip_alt": None,       # tip radius for every odd slot (None = all equal)
        "gaps": [[0, 26], [180, 26]],  # [centre_deg, width_deg]
    },
    "director": {
        "seed": 7,
        "candidates": 1500,
        "spawn_x": [-0.5, 0.5],
        "spawn_y": [-0.5, -0.25],
        "first_death": [0.45, 2.0],   # refs: 0.67 .. 0.90 s; a calmer start (hold) is allowed
        "escape_time": [20.0, 60.0],  # sim time; the binding constraint is "length" (video time)
        "target_escape": 38.0,
        "length": [32.0, 38.0],       # final video length (after the cut-in start), user target 32 .. 38 s
        "target_length": 35.0,
        # lifetime ramp (s) the director aims for: refs' shape, stretched for ~55 s and a calmer start
        "ramp": [0.9, 1.3, 2.0, 2.8, 3.6, 4.4, 5.1, 5.7, 6.2, 6.6, 6.9, 7.1],
        "min_deaths": 7,              # refs: 8 .. 10 in ~45 s; 32-38 s videos -> 7+
        "max_lifetime": 8.5,         # no ball may bore the viewer longer than this
        "min_bounces": 20,
    },
    "colors": {
        # Ball palette, in order (measured hues). "white" = ball #10, then repeat.
        "ball_hues": [0, 30, 60, 120, 180, 210, 270, 300, 330, "white"],
        "ball_sat": 0.90,
        "ball_val": 0.92,
        "background": [0, 0, 0],
        "hue_period": 3.0,            # s per full hue revolution (ring + trails), measured
    },
    "style": {
        "ring_mode": "cycle",        # cycle | white | rainbow
        "ring_sat": 0.62,
        "ring_val": 0.97,
        "spike_mode": "same",        # same | per_slot
        "ball_mode": "glossy",       # glossy | flat
        "ball_glow": 0.45,           # glow alpha (0 = off)
        "corpse_mode": "glossy",     # glossy | flat
        "trails": True,
        "trail_width": 0.0115,       # R (measured ~3 px at R = 252)
        "trail_sat": 0.38,
        "trail_core": 0.55,          # white core alpha
        "particles_death": 60,
        "particles_shatter": 900,
        "watermark": "",             # your own handle, drawn dim in the centre (refs do this)
    },
    "text": {
        "title": "The Butterfly Effect of a Bouncing Ball",
        "title_y_frac": 0.152,
        "title_size_frac": 0.0325,    # of width
        "bottom": "Did you recognize the music?",
        "bottom_y_frac": 0.878,
        "bottom_size_frac": 0.0265,
        "font": "Inter",
    },
    "audio": {
        "enabled": True,
        "melody": "fur_elise",       # see butterfly/audio.py MELODIES
        "sample_rate": 44100,
        "note_on": ["bounce", "death"],
        "volume": 0.8,
        "bounce_sample": None,        # e.g. "assets/sounds/deep_meow.mp3" -> plays on every bounce
        "bounce_sample_mode": "pitched",  # pitched = tuned to the melody | plain = original pitch
    },
}


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(preset: str | Path | None = None, overrides: dict | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    if preset:
        p = Path(preset)
        if not p.exists():
            p = ROOT / "presets" / f"{preset}.json"
        if not p.exists():
            raise FileNotFoundError(f"preset not found: {preset}")
        cfg = deep_merge(cfg, json.loads(p.read_text()))
        cfg["_preset_name"] = p.stem
    if overrides:
        cfg = deep_merge(cfg, overrides)
    return cfg
