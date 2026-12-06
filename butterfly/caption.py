"""Post caption for every rendered video: a fitting description + exactly 5 hashtags.

Rule (see CLAUDE.md): every video gets a caption, and no caption may repeat.
The text is built from the video's actual story (number of balls, escape
second, melody, look) and checked against captions/history.json, so the same
description or the same hashtag set is never used twice.
"""
from __future__ import annotations

import fcntl
import json
import random
from pathlib import Path

from .config import ROOT

HISTORY = ROOT / "captions" / "history.json"

MELODY_NAMES = {
    "fur_elise": "Für Elise",
    "ode_to_joy": "Ode to Joy",
    "mountain_king": "In the Hall of the Mountain King",
    "minuet_in_g": "Minuet in G",
    "twinkle": "Twinkle Twinkle Little Star",
    "jingle_bells": "Jingle Bells",
    "can_can": "Can-can (Infernal Galop)",
}

LOOKS = {
    "neon_trails": "neon trails",
    "mono_gear": "white gear ring",
    "rainbow_ring": "rainbow ring",
    "crystal_duo": "crystal spikes",
    "meow_sunset": "golden spikes",
    "aurora_pulse": "aurora colours",
    "fahh_ember": "ember colours",
    "rizz_toxic": "toxic colours",
    "frost_bite": "frost colours",
    "rizz_goldrush": "gold rush colours",
    "meow_bubblegum": "bubblegum colours",
    "fahh_prism": "prism colours",
    "elevator_lounge": "lounge colours",
    "circle_teal_ruby": "teal and ruby",
    "elevator_loop": "lounge colours",
    "feelgood_prism": "colour-cycling ring",
    "feelgood_tones": "colour-cycling ring",
    "jupiter_orbit": "Jupiter colours",
    "jupiter_neon": "neon spikes",
}

HOOKS = [
    "Every ball that dies changes the fate of the next one.",
    "One tiny nudge at the start decides everything.",
    "Ball {balls} finally found the way out.",
    "{deaths} balls had to fall so one could escape.",
    "Nobody makes it out alone.",
    "Watch the graveyard build the path to freedom.",
    "It took {escape} seconds and {deaths} failed attempts.",
    "The first ball never had a chance. The last one did.",
    "Each failure becomes a stepping stone.",
    "Chaos, but every bounce plays a note.",
    "Small change, huge consequence.",
    "Same start, same drop, completely different ending.",
]

MIDDLES = [
    "Every bounce plays the next note of a song.",
    "Listen closely: the collisions are the music.",
    "New look ({look}), same butterfly effect.",
    "Count the grey balls: each one is a lost attempt.",
    "No editing, just physics.",
    "Ball #{balls} is the one to watch.",
    "The melody only exists because the balls collide.",
    "Pure physics, zero luck.",
]

CTAS = [
    "Did you recognize the music? 🎵",
    "Which ball were you rooting for?",
    "Guess the song before the escape 👀",
    "Watch it again and follow the first ball.",
    "Comment the song name 🎹",
    "Did you see the escape coming?",
    "Which colour should win next time?",
    "Rate the escape from 1 to 10 👇",
]

CLASSICAL_TAGS = {"#pianomusic", "#classicalmusic"}  # only fit the built-in piano melodies
CORE_TAGS = ["#butterflyeffect", "#satisfying", "#physics", "#bouncingball", "#oddlysatisfying"]
EXTRA_TAGS = ["#simulation", "#physicssimulation", "#satisfyingvideo", "#chaos", "#chaostheory",
              "#fyp", "#foryou", "#viral", "#music", "#pianomusic", "#classicalmusic",
              "#mesmerizing", "#loop", "#visualart", "#science"]
MELODY_TAGS = {"can_can": "#cancan", "jingle_bells": "#jinglebells", "twinkle": "#twinkletwinkle", "minuet_in_g": "#minuet", "fur_elise": "#furelise", "ode_to_joy": "#odetojoy", "mountain_king": "#hallofthemountainking"}


def _load():
    try:
        return json.loads(HISTORY.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def make_caption(report: dict, melody: str, video_name: str, sound_tag: str | None = None,
                 music: bool = True, pools: dict | None = None) -> dict:
    """Thread/process safe: parallel renders lock the history while picking."""
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORY.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _make_caption(report, melody, video_name, sound_tag, music, pools)


def _make_caption(report: dict, melody: str, video_name: str, sound_tag: str | None = None,
                  music: bool = True, pools: dict | None = None) -> dict:
    """pools: optional template set of another video format (hooks/middles/ctas/core_tags/extra_tags)."""
    P = pools or {}
    hist = _load()
    used_text = {h["description"] for h in hist}
    used_tags = {tuple(sorted(h["hashtags"])) for h in hist}
    used_hooks = {h.get("hook") for h in hist[-len(P.get("hooks", HOOKS)) + 1:]}  # rotate hooks before reusing
    deaths = len(report.get("deaths", []))
    facts = {
        "deaths": deaths,
        "balls": deaths + 1,
        "escape": int(round(report.get("escape_time_video") or report.get("escape_time") or report.get("duration", 0))),
        "look": LOOKS.get(report.get("preset"), "new look"),
        **report.get("facts", {}),
    }
    rng = random.Random(f"{video_name}-{len(hist)}")
    musical = ("note", "music", "melody", "song")
    pool = (lambda lst: lst) if music else (lambda lst: [x for x in lst if not any(w in x.lower() for w in musical)])
    hooks_all, middles, ctas = pool(P.get("hooks", HOOKS)), pool(P.get("middles", MIDDLES)), pool(P.get("ctas", CTAS))
    core_tags, extra_tags = P.get("core_tags", CORE_TAGS), P.get("extra_tags", EXTRA_TAGS)
    for _ in range(500):
        hooks = [h for h in hooks_all if h not in used_hooks] or hooks_all
        hook = rng.choice(hooks)
        text = " ".join(s.format(**facts) for s in (hook, rng.choice(middles), rng.choice(ctas)))
        extra = extra_tags if melody else [t for t in extra_tags if t not in CLASSICAL_TAGS]
        if not music:
            extra = [t for t in extra if t not in {"#music", "#pianomusic", "#classicalmusic"}]
        tags = rng.sample(core_tags, 2) + rng.sample(extra, 2)
        tags.append(MELODY_TAGS.get(melody, rng.choice(extra)))
        if sound_tag:  # the bounce sound is part of the hook -> always tag it
            tags[rng.randrange(2, 4)] = sound_tag
        if len(set(tags)) != 5:
            continue
        if text not in used_text and tuple(sorted(tags)) not in used_tags:
            break
    else:
        raise RuntimeError("no unused caption left - extend the template lists in butterfly/caption.py")
    entry = {"video": video_name, "hook": hook, "description": text, "hashtags": tags,
             "melody": MELODY_NAMES.get(melody, melody)}
    hist.append(entry)
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(hist, indent=2, ensure_ascii=False))
    return entry


def caption_text(entry: dict) -> str:
    credit = f"\n{entry['credit']}" if entry.get("credit") else ""
    return f"{entry['description']}{credit}\n\n{' '.join(entry['hashtags'])}\n"
