"""simulate -> direct -> render -> soundtrack -> encode (atomic) -> report."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .audio import build_soundtrack
from .caption import caption_text, make_caption
from .director import direct
from .render import Renderer


def _ffmpeg_cmd(cfg, w, h, fps, audio, out):
    v = cfg["video"]
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", audio]
    cmd += ["-c:v", "libx264", "-preset", v["preset"], "-crf", str(v["crf"]),
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart"]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [out]
    return cmd


def run(cfg: dict, out_path: str | Path, verbose: bool = True, max_frames: int | None = None,
        caption: bool = True) -> dict:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if verbose:
        print(f"[direct] searching spawn points (seed={cfg['director']['seed']}) ...")
    sim, arena, report = direct(cfg, verbose=verbose)
    if report["warnings"]:
        print(f"[direct] WARNING best candidate violates: {report['warnings']}")
    fps = int(cfg["video"]["fps"])
    start = sim.start_time(cfg)
    skip = int(round(start * fps))            # frames simulated + drawn for state, not encoded
    total = len(sim.frames)
    loop = bool(cfg["video"].get("loop_restart")) and skip > 0 and sim.escape_time is not None
    body = total - skip
    n = body + (skip if loop else 0)          # loop: append the run's own first `skip` frames
    if max_frames is not None:
        n = min(max_frames, n)
    duration = n / fps
    if verbose:
        print(f"[direct] spawn={report['spawn']} escape={report['escape_time'] and round(report['escape_time'], 2)}s "
              f"deaths={len(report['deaths'])} bounces={report['bounces']} frames={n} ({duration:.2f}s) "
              f"cut-in at {start:.2f}s")

    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        audio = None
        if cfg["audio"]["enabled"]:
            audio = os.path.join(tmp, "audio.wav")
            report["audio"] = build_soundtrack(cfg, sim, duration, audio, offset=skip / fps,
                                               loop_head=loop, total_sim=total / fps)
        tmp_video = os.path.join(tmp, "video" + out_path.suffix)
        r = Renderer(cfg, arena, sim)
        proc = subprocess.Popen(_ffmpeg_cmd(cfg, r.W, r.H, fps, audio, tmp_video),
                                stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(skip):  # pre-roll: build corpses/particles/effects state
            r.render_frame(i)
        try:
            r2 = None
            for k in range(n):
                if k < body:
                    proc.stdin.write(r.render_frame(skip + k))
                else:  # loop head: a fresh run from t=0 up to the cut-in frame
                    if r2 is None:
                        r2 = Renderer(cfg, arena, sim)
                    proc.stdin.write(r2.render_frame(k - body))
                i = k
                if verbose and (i % (fps * 5) == 0 or i == n - 1):
                    print(f"[render] frame {i + 1}/{n}  {time.time() - t0:6.1f}s", flush=True)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        err = proc.stderr.read().decode(errors="replace")
        code = proc.wait()
        if code != 0:
            raise RuntimeError(f"ffmpeg failed ({code}): {err}")
        os.replace(tmp_video, out_path)  # atomic: never leave a half-written video
    report.update({
        "output": str(out_path), "frames": n, "fps": fps, "duration": round(duration, 3),
        "width": r.W, "height": r.H, "preset": cfg.get("_preset_name"),
        "ring_diameter_frac": cfg["video"]["ring_diameter_frac"],
        "length_target": cfg["director"].get("length", [30, 60]),
        "first_death_window": cfg["director"]["first_death"] if not skip else [0, 3.5],
        "cut_in": round(skip / fps, 3),
        "loop_restart": loop,
        "deaths_in_video": sum(1 for t in report["deaths"] if t >= skip / fps),
        "first_ball_index": sim.frames[skip]["idx"],
        "escape_time_video": report["escape_time"] and round(report["escape_time"] - skip / fps, 3),
        "ball_hues": cfg["colors"]["ball_hues"],
        "render_seconds": round(time.time() - t0, 1),
    })
    out_path.with_suffix(".json").write_text(json.dumps(report, indent=2))
    if caption and max_frames is None:  # only finished videos get a (never repeating) post caption
        au = cfg["audio"]
        snd = au.get("caption_sound_tag") if au["enabled"] and au.get("bounce_sample") else None
        own_music = bool(au.get("song") or au.get("melody_source")  # not a built-in piano melody
                         or (au.get("bounce_sample") and au.get("bounce_sample_mode") == "plain"))  # sample plays no melody
        snd = snd or (au.get("caption_sound_tag") if au["enabled"] and own_music else None)
        cap = make_caption(report, au["melody"] if au["enabled"] and not own_music else "", out_path.name, snd,
                           music=au.get("caption_music", True))
        if au.get("credit"):
            cap["credit"] = au["credit"]   # licence attribution (e.g. CC BY music)
        report["caption"] = cap
        out_path.with_name(out_path.stem + "_caption.txt").write_text(caption_text(cap))
        out_path.with_suffix(".json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        if verbose:
            print("[caption]\n" + caption_text(cap))
    if verbose:
        print(f"[done] {out_path} in {report['render_seconds']}s")
    return report
