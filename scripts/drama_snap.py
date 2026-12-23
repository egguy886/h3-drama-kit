#!/usr/bin/env python3
"""Speech-protected 3-frame Crash-Zoom post-processor for MiniMax H3 short dramas.

MiniMax H3 physically renders "200ms snap / crash zooms" over 1.7-3.5 seconds regardless of prompt wording.
Adapted and upgraded from loopforge0/minimaxh3-shots-skills `snap.py` (MIT) with two drama-production upgrades:
  1. Multi-shot tail isolation: automatically detects the last hard cut (`--shot-start auto`) when a 15s segment
     ends with a dedicated crash-zoom shot (e.g. `[Shot 5]`), ramping only the zoom shot and losslessly re-joining
     earlier shots.
  2. Speech-end protection: analyzes 16kHz audio RMS inside the zoom shot so off-screen `<scenetrans>` dialogue
     landing over the opening waist-up hold plays at 100% natural 1.0x human speed; only the post-speech zoom
     travel frames are compressed to `--target-frames` (default 3 frames = 0.125s @ 24fps) with pitch-preserved
     chained `atempo` audio.

Usage:
  python3 scripts/drama_snap.py input.mp4 output.mp4 [--shot-start auto|7.83] [--target-frames 3] [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def probe_fps_and_duration(video: Path) -> tuple[float, float, bool]:
    out = subprocess.check_output(
        [
            FFPROBE, "-v", "error",
            "-show_entries", "stream=codec_type,r_frame_rate",
            "-show_entries", "format=duration",
            "-of", "json", str(video),
        ],
        text=True,
    )
    info = json.loads(out)
    fps = 24.0
    has_audio = False
    for st in info.get("streams", []):
        if st.get("codec_type") == "video" and st.get("r_frame_rate"):
            num, _, den = st["r_frame_rate"].partition("/")
            fps = float(num) / float(den or 1.0)
        elif st.get("codec_type") == "audio":
            has_audio = True
    dur = float(info.get("format", {}).get("duration", 0.0))
    return fps, dur, has_audio


def detect_last_hard_cut(video: Path, fps: float, min_tail_sec: float = 3.5) -> float:
    """Return timestamp (seconds) of the last hard cut if multi-shot, else 0.0."""
    raw = subprocess.check_output(
        [FFMPEG, "-v", "error", "-i", str(video), "-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"]
    )
    frame_bytes = 64 * 36
    n_frames = len(raw) // frame_bytes
    if n_frames < int(fps * (min_tail_sec + 1.5)):
        return 0.0
    means_diff: list[float] = []
    prev = raw[:frame_bytes]
    for idx in range(1, n_frames):
        cur = raw[idx * frame_bytes:(idx + 1) * frame_bytes]
        diff = sum(abs(a - b) for a, b in zip(cur, prev)) / frame_bytes
        means_diff.append(diff)
        prev = cur
    max_search_idx = n_frames - int(fps * min_tail_sec)
    min_search_idx = int(fps * 1.0)
    if max_search_idx <= min_search_idx:
        return 0.0
    # A hard cut typically spikes > 24 gray levels and >= 3.2x local median
    median_diff = sorted(means_diff)[len(means_diff) // 2] + 1e-5
    candidates = [
        i + 1
        for i in range(min_search_idx, max_search_idx)
        if means_diff[i] > max(22.0, median_diff * 3.2)
    ]
    return (candidates[-1] / fps) if candidates else 0.0


def ssim_against_ref(video: Path, ref_png: Path) -> list[float]:
    out = subprocess.run(
        [
            FFMPEG, "-v", "error", "-i", str(video), "-loop", "1", "-i", str(ref_png),
            "-filter_complex", "[0:v]scale=32:-2[a];[a][1:v]ssim=stats_file=-",
            "-shortest", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [float(x) for x in re.findall(r"All:([0-9.]+)", out)]


def detect_zoom_window_frames(shot_video: Path) -> tuple[int, int] | None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        first, last = tmp / "first.png", tmp / "last.png"
        subprocess.run(
            [FFMPEG, "-v", "error", "-y", "-i", str(shot_video), "-vf", "scale=32:-2", "-frames:v", "1", str(first)],
            check=True,
        )
        subprocess.run(
            [
                FFMPEG, "-v", "error", "-y", "-sseof", "-0.1", "-i", str(shot_video),
                "-vf", "scale=32:-2", "-update", "1", str(last),
            ],
            check=True,
        )
        to_first = ssim_against_ref(shot_video, first)
        to_last = ssim_against_ref(shot_video, last)
    n = min(len(to_first), len(to_last))
    if n < 20 or (max(to_first) - min(to_first)) < 0.15:
        return None
    head = max(to_first[:8])
    low = min(to_first)
    start = max(0, next(i for i in range(n) if to_first[i] < head - 0.15 * (head - low)) - 2)
    floor = min(to_last[:start + 1])
    end = next((i for i in range(start, n) if to_last[i] >= floor + 0.92 * (1.0 - floor)), n - 1)
    return (start, end + 1) if end > start else None


def detect_opening_speech_end(shot_video: Path, max_speech_window_sec: float = 3.2, db_threshold: float = -26.5) -> float:
    """Detect trailing edge of opening off-screen/on-screen dialogue in the first ~3.2s of the zoom shot."""
    pcm = subprocess.check_output(
        [FFMPEG, "-v", "error", "-i", str(shot_video), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    )
    n_samples = len(pcm) // 2
    if n_samples == 0:
        return 0.0
    samples = struct.unpack(f"<{n_samples}h", pcm[:n_samples * 2])
    win = 1600  # 0.10s windows
    limit_samples = min(n_samples, int(16000 * max_speech_window_sec))
    last_active_t = 0.0
    saw_speech_burst = False
    for offset in range(0, limit_samples - win + 1, win):
        chunk = samples[offset:offset + win]
        rms = math.sqrt(sum((x / 32768.0) ** 2 for x in chunk) / win)
        db = 20.0 * math.log10(rms + 1e-7)
        if db >= -19.5:
            saw_speech_burst = True
        if saw_speech_burst and db >= db_threshold:
            last_active_t = (offset + win) / 16000.0
    return (last_active_t + 0.08) if saw_speech_burst else 0.0


def build_atempo_chain(factor: float) -> str:
    stages: list[str] = []
    rem = factor
    while rem > 2.0:
        stages.append("atempo=2.0")
        rem /= 2.0
    stages.append(f"atempo={max(0.5, rem):.4f}")
    return ",".join(stages)


def drama_snap(
    src: Path,
    dst: Path,
    *,
    shot_start: str = "auto",
    target_frames: int = 3,
    protect_speech: bool = True,
) -> dict:
    fps, total_dur, has_audio = probe_fps_and_duration(src)
    cut_t = detect_last_hard_cut(src, fps) if shot_start == "auto" else float(shot_start)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shot_clip = tmp / "zoom_shot.mp4"
        if cut_t > 0.2:
            subprocess.run(
                [
                    FFMPEG, "-v", "error", "-y", "-ss", f"{cut_t:.4f}", "-i", str(src),
                    "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p",
                    *(["-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"]),
                    str(shot_clip),
                ],
                check=True,
            )
        else:
            cut_t = 0.0
            shot_clip = src

        win = detect_zoom_window_frames(shot_clip)
        if not win:
            shutil.copy2(src, dst)
            return {"ramped": False, "reason": "no_zoom_detected", "cut_t": cut_t}

        a_frame, b_frame = win
        z_t0 = cut_t + (a_frame / fps)
        z_t1 = cut_t + (b_frame / fps)

        speech_guard_t = 0.0
        if protect_speech and has_audio:
            rel_speech_end = detect_opening_speech_end(shot_clip)
            if rel_speech_end > 0.0:
                speech_guard_t = cut_t + rel_speech_end
                if speech_guard_t > z_t0 and (z_t1 - speech_guard_t) >= (target_frames + 4) / fps:
                    z_t0 = speech_guard_t

        span_frames = round((z_t1 - z_t0) * fps)
        if span_frames <= target_frames:
            shutil.copy2(src, dst)
            return {"ramped": False, "reason": "already_fast", "span_frames": span_frames}

        target_dur = target_frames / fps
        factor = (z_t1 - z_t0) / target_dur

        fc = (
            f"[0:v]trim=end={z_t0:.4f},setpts=PTS-STARTPTS[v0];"
            f"[0:v]trim=start={z_t0:.4f}:end={z_t1:.4f},setpts=(PTS-STARTPTS)/{factor:.4f}[v1];"
            f"[0:v]trim=start={z_t1:.4f},setpts=PTS-STARTPTS[v2];"
            f"[v0][v1][v2]concat=n=3:v=1:a=0,fps={fps:g}[v]"
        )
        maps = ["-map", "[v]"]
        if has_audio:
            fc += (
                f";[0:a]atrim=end={z_t0:.4f},asetpts=PTS-STARTPTS[a0];"
                f"[0:a]atrim=start={z_t0:.4f}:end={z_t1:.4f},asetpts=PTS-STARTPTS,{build_atempo_chain(factor)}[a1];"
                f"[0:a]atrim=start={z_t1:.4f},asetpts=PTS-STARTPTS[a2];"
                f"[a0][a1][a2]concat=n=3:v=0:a=1[a]"
            )
            maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]

        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                FFMPEG, "-v", "error", "-y", "-i", str(src),
                "-filter_complex", fc, *maps,
                "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(dst),
            ],
            check=True,
        )

    _, out_dur, _ = probe_fps_and_duration(dst)
    return {
        "ramped": True,
        "cut_t": round(cut_t, 3),
        "speech_protected_until_s": round(speech_guard_t, 3),
        "zoom_window_s": [round(z_t0, 3), round(z_t1, 3)],
        "original_zoom_frames": span_frames,
        "target_frames": target_frames,
        "speed_factor": round(factor, 2),
        "input_duration_s": round(total_dur, 3),
        "output_duration_s": round(out_dur, 3),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Speech-protected 3-frame crash-zoom post-processor for H3 short dramas.")
    ap.add_argument("input", type=Path, help="Raw rendered MP4")
    ap.add_argument("output", type=Path, help="Output snapped MP4")
    ap.add_argument("--shot-start", default="auto", help="'auto' (detect last hard cut) or start second (e.g. 7.83 or 0)")
    ap.add_argument("--target-frames", type=int, default=3, help="Target zoom duration in frames (default: 3 = 0.125s @ 24fps)")
    ap.add_argument("--no-speech-protect", action="store_true", help="Disable speech-end audio RMS guard")
    ap.add_argument("--json", action="store_true", help="Print JSON report")
    args = ap.parse_args(argv)

    rep = drama_snap(
        args.input,
        args.output,
        shot_start=args.shot_start,
        target_frames=args.target_frames,
        protect_speech=not args.no_speech_protect,
    )
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    elif rep.get("ramped"):
        zw = rep["zoom_window_s"]
        print(
            f"[DRAMA SNAP OK] zoom {zw[0]:.2f}s-{zw[1]:.2f}s ({rep['original_zoom_frames']}f -> {rep['target_frames']}f, "
            f"{rep['speed_factor']}x, speech_guard={rep['speech_protected_until_s']}s) | "
            f"{rep['input_duration_s']}s -> {rep['output_duration_s']}s -> {args.output}"
        )
    else:
        print(f"[DRAMA SNAP SKIPPED] {rep.get('reason')} -> copied unchanged to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
