"""Video measurement toolkit - used both to reverse-engineer NEW reference
videos (tools/analyze_reference.py) and to QA our own renders (tools/qa.py).

Everything is measured on a 576 px wide copy and expressed in ring-radius
units (R) and seconds, so numbers are comparable across resolutions.
"""
from __future__ import annotations

import colorsys
import json
import subprocess

import numpy as np

AW = 576  # analysis width


def probe(path: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,duration:format=duration",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def frames(path: str, fps: float | None = None, width: int = AW):
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    w, h = int(v["width"]), int(v["height"])
    H = int(round(h * width / w / 2) * 2)
    vf = f"scale={width}:{H}" + (f",fps={fps}" if fps else "")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = width * H * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(H, width, 3)
    finally:  # consumer may stop early -> stop ffmpeg quietly
        p.kill()
        p.wait()


def fit_ring(img: np.ndarray, y_lo=0.22, y_hi=0.80):
    """Least-squares circle through the outermost bright pixel per angle."""
    a = img.astype(float)
    m = a.max(2) > 90
    H = a.shape[0]
    m[: int(H * y_lo)] = False
    m[int(H * y_hi):] = False
    ys, xs = np.nonzero(m)
    cx, cy = xs.mean(), ys.mean()
    R = 0.0
    for _ in range(5):
        ang = np.arctan2(ys - cy, xs - cx)
        r = np.hypot(xs - cx, ys - cy)
        idx = np.digitize(ang, np.linspace(-np.pi, np.pi, 181))
        px, py = [], []
        for b in range(1, 181):
            s = idx == b
            if s.sum() < 5:
                continue
            k = np.argmax(r * s)
            px.append(xs[k]); py.append(ys[k])
        px, py = np.array(px, float), np.array(py, float)
        # drop angles where the ring has a gap (their outermost pixel is something inside)
        rr = np.hypot(px - cx, py - cy)
        keep = rr > 0.95 * np.median(rr)
        px, py = px[keep], py[keep]
        A = np.c_[2 * px, 2 * py, np.ones_like(px)]
        sol = np.linalg.lstsq(A, px ** 2 + py ** 2, rcond=None)[0]
        cx, cy = sol[0], sol[1]
        R = float(np.sqrt(sol[2] + cx * cx + cy * cy))
    return float(cx), float(cy), R


def track(path: str, cx: float, cy: float, R: float, inner=0.84):
    """Per-frame centroid of the largest saturated blob inside the ring
    (= the live ball). Returns list of (x, y, rgb) in R units or None."""
    from scipy import ndimage  # optional dependency, analysis only
    out = []
    yy = xx = None
    for a in frames(path):
        if yy is None:
            yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
            inside = np.hypot(xx - cx, yy - cy) < R * inner
            min_px = max(20, int(0.3 * np.pi * (0.045 * R) ** 2))
        a16 = a.astype(np.int16)
        mx, mn = a16.max(2), a16.min(2)
        sat = (mx - mn) / np.maximum(mx, 1)
        m = inside & (mx > 140) & (sat > 0.55)
        lab, n = ndimage.label(m)
        best = None
        if n:
            sizes = ndimage.sum(m, lab, range(1, n + 1))
            k = int(np.argmax(sizes))
            if sizes[k] > min_px:
                ys, xs = np.nonzero(lab == k + 1)
                best = ((xs.mean() - cx) / R, (ys.mean() - cy) / R, a[ys, xs].mean(0).tolist())
        out.append(best)
    return out


def summarize_track(tr, fps: float, spawn=None) -> dict:
    """Deaths (= teleports back to the spawn), ball hue sequence, gravity."""
    jumps, prev = [], None
    for i, p in enumerate(tr):
        if p is None:
            continue
        if prev is not None:
            pi, pp = prev
            if np.hypot(p[0] - pp[0], p[1] - pp[1]) > 0.16:  # teleport (spawn filter below)
                jumps.append(i)
        prev = (i, p)
    # keep only jumps that land near the most common spawn point
    starts = [tr[j] for j in jumps if tr[j]]
    if spawn is not None:  # known spawn (our own renders): robust against glow effects
        sx, sy = spawn
        jumps = [j for j in jumps if tr[j] and np.hypot(tr[j][0] - sx, tr[j][1] - sy) < 0.08]
    elif starts:
        sx = np.median([s[0] for s in starts]); sy = np.median([s[1] for s in starts])
        jumps = [j for j in jumps if tr[j] and np.hypot(tr[j][0] - sx, tr[j][1] - sy) < 0.08]
    else:
        sx = sy = None
    # the death burst / glow effects can flicker for a few frames -> one death per 0.3 s max
    deb = []
    for j in jumps:
        if not deb or j - deb[-1] > 0.3 * fps:
            deb.append(j)
    jumps = deb
    hues = []
    for j in [0] + jumps:
        k = j
        while k < len(tr) and tr[k] is None:
            k += 1
        if k < len(tr):
            h, s, v = colorsys.rgb_to_hsv(*[c / 255 for c in tr[k][2]])
            hues.append(round(h * 360))
    # gravity from the free fall right after each spawn (first 12 frames)
    gs = []
    for j in [0] + jumps:
        seg = [(i, tr[i][1]) for i in range(j, min(j + 12, len(tr))) if tr[i]]
        if len(seg) >= 8:
            t = np.array([s[0] for s in seg]) / fps
            y = np.array([s[1] for s in seg])
            c = np.polyfit(t, y, 2)
            if c[0] > 0:
                gs.append(2 * c[0])
    deaths = [round(j / fps, 2) for j in jumps]
    return {
        "spawn": None if sx is None else [round(float(sx), 3), round(float(sy), 3)],
        "death_times": deaths,
        "lifetimes": [round(b - a, 2) for a, b in zip([0.0] + deaths, deaths)],
        "ball_hues": hues,
        "gravity_R_per_s2": round(float(np.median(gs)), 2) if gs else None,
        "tracked_frames": sum(1 for p in tr if p),
        "frames": len(tr),
    }
