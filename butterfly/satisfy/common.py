"""Shared pieces of the 15-second satisfying test videos (format 3).

Every video: 1080x1920, 60 fps, exactly 900 frames (15.000 s), H.264 + AAC,
built so frame 899 flows into frame 0 (seamless TikTok loop).
"""
from __future__ import annotations

import colorsys
import math
import os
import subprocess
import tempfile
import wave
from pathlib import Path

import cairo
import numpy as np

W, H, FPS = 1080, 1920, 60
DURATION = 15.0
N_FRAMES = int(DURATION * FPS)
SR = 44100


def hsv(h, s, v):
    return colorsys.hsv_to_rgb((h % 360.0) / 360.0, s, v)


def mix(a, b, k):
    return tuple(x * (1 - k) + y * k for x, y in zip(a, b))


def ease(p):  # smooth in/out (cubic)
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def ease_out(p):
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def rrect(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


_KEEP: list = []


def dithered_bg(inner, outer, cx=W / 2, cy=H / 2, radius=H * 0.8, vignette=0.0):
    """Radial studio gradient, float-computed + triangular dither (no 8-bit banding rings)."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    k = np.clip(np.hypot(xx - cx, yy - cy) / radius, 0, 1)[..., None]
    k = k ** 1.4
    rgb = (np.array(inner, np.float32) * (1 - k) + np.array(outer, np.float32) * k) * 255
    rng = np.random.default_rng(7)
    rgb += rng.uniform(-1, 1, rgb.shape) + rng.uniform(-1, 1, rgb.shape)
    rgb = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    bgra = np.empty((H, W, 4), np.uint8)
    bgra[..., 0], bgra[..., 1], bgra[..., 2], bgra[..., 3] = rgb[..., 2], rgb[..., 1], rgb[..., 0], 255
    buf = bytearray(bgra.tobytes())
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, W, H, W * 4)
    _KEEP.append(buf)  # cairo does not own the pixels -> keep them alive
    return surf


# ----------------------------------------------------------------------------- audio
class Mixer:
    def __init__(self, seconds=DURATION + 1.0):
        self.buf = np.zeros(int(seconds * SR))
        self.rng = np.random.default_rng(3)

    def put(self, sig, t, gain=1.0, pan=0.0):
        i = int(t * SR)
        if i < 0 or i >= len(self.buf):
            return
        j = min(len(self.buf), i + len(sig))
        self.buf[i:j] += sig[: j - i] * gain

    def write(self, path, length=DURATION, wrap=True, peak=0.89):
        """wrap=True folds the tail after `length` onto the start -> the audio loops seamlessly too."""
        n = int(length * SR)
        out = self.buf[:n].copy()
        if wrap:
            tail = self.buf[n:]
            out[: len(tail)] += tail[: n]
        out = out / (np.max(np.abs(out)) or 1.0) * peak
        pcm = (np.clip(out, -1, 1) * 32767).astype("<i2")
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())


def _t(d):
    return np.arange(int(d * SR)) / SR


def tick(freq=3200.0, rng=None, bright=1.0):
    """Precise mechanical click: tiny noise transient + short resonant ping."""
    rng = rng or np.random.default_rng(0)
    t = _t(0.05)
    n = rng.standard_normal(len(t)) * np.exp(-t * 900) * 0.6
    ping = np.sin(2 * np.pi * freq * t) * np.exp(-t * 160) * bright
    return n + ping


def mallet(freq, dur=0.9, bright=1.0):
    """Marimba / soft bell: inharmonic partials typical of struck bars."""
    t = _t(dur)
    out = np.zeros_like(t)
    for ratio, amp, dec in ((1.0, 1.0, 4.0), (3.93, 0.35 * bright, 11.0), (9.5, 0.12 * bright, 22.0)):
        out += amp * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t * dec)
    return out * np.minimum(1, t / 0.002)


def bell(freq, dur=2.2):
    t = _t(dur)
    out = np.zeros_like(t)
    for ratio, amp, dec in ((1.0, 1.0, 1.6), (2.0, 0.5, 2.4), (2.76, 0.35, 3.2), (5.4, 0.15, 5.0)):
        out += amp * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t * dec)
    return out * np.minimum(1, t / 0.003)


def thunk(freq=85.0, dur=0.35, rng=None):
    rng = rng or np.random.default_rng(1)
    t = _t(dur)
    body = np.sin(2 * np.pi * (freq + 60 * np.exp(-t * 40)) * t) * np.exp(-t * 14)
    n = rng.standard_normal(len(t))
    n = np.convolve(n, np.ones(30) / 30, "same") * np.exp(-t * 60) * 0.8
    return body + n


def whoosh(dur=0.5, lo=300, hi=2500, rng=None):
    """Band-limited noise swell (air / flip / slide)."""
    rng = rng or np.random.default_rng(2)
    t = _t(dur)
    n = rng.standard_normal(len(t))
    k1 = max(2, int(SR / hi))
    k2 = max(k1 + 1, int(SR / lo))
    band = np.convolve(n, np.ones(k1) / k1, "same") - np.convolve(n, np.ones(k2) / k2, "same")
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    return band * env


def glass_tick(freq, rng=None):
    """Bright glassy plink for a marble hitting a metal pin."""
    t = _t(0.25)
    out = np.sin(2 * np.pi * freq * t) * np.exp(-t * 28) + 0.4 * np.sin(2 * np.pi * freq * 2.71 * t) * np.exp(-t * 45)
    return out * np.minimum(1, t / 0.0008)


PENTA = [0, 2, 4, 7, 9]


def penta_hz(step, base=60):
    o, k = divmod(step, len(PENTA))
    return 440.0 * 2 ** ((base + 12 * o + PENTA[k] - 69) / 12)


MAJOR = [0, 2, 4, 5, 7, 9, 11]


def major_hz(step, base=60):
    o, k = divmod(step, len(MAJOR))
    return 440.0 * 2 ** ((base + 12 * o + MAJOR[k] - 69) / 12)


# ----------------------------------------------------------------------------- encode
def encode(render_frame, mixer: Mixer, out_path: str | Path):
    """Pipe exactly N_FRAMES frames + 15.000 s of audio into an MP4 (atomic write)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        wav = os.path.join(tmp, "a.wav")
        mixer.write(wav)
        tmpv = os.path.join(tmp, "v.mp4")
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "16",
               "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart",
               "-c:a", "aac", "-b:a", "192k", "-t", f"{DURATION:.3f}", tmpv]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(N_FRAMES):
            p.stdin.write(render_frame(i))
        p.stdin.close()
        err = p.stderr.read().decode(errors="replace")
        if p.wait() != 0:
            raise RuntimeError(err)
        os.replace(tmpv, out_path)
    return out_path
