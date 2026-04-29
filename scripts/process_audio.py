#!/usr/bin/env python3
"""Audio processing for v2a evaluation: mute / extract / split.

Modes:
    mute    -> output silent video (model input)
    extract -> output original audio track only (ground-truth reference)
    split   -> output BOTH muted video + audio reference (default for eval)

Examples:
    python process_audio.py --input ./raw --mode split --out ./eval_set
    python process_audio.py --input video.mp4 --mode mute --out ./out
    python process_audio.py --input ./raw --mode split --out ./eval_set --resize 720p
"""
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path


VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".flv"}

RESIZE_PRESETS = {
    "480p": "scale=-2:480",
    "720p": "scale=-2:720",
    "1080p": "scale=-2:1080",
}


def find_videos(input_path: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path] if input_path.suffix.lower() in VIDEO_EXTS else []
    if not input_path.is_dir():
        return []
    return sorted(p for p in input_path.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS)


def has_audio_track(video: Path) -> bool:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=index",
        "-of", "json",
        str(video),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        data = json.loads(proc.stdout or "{}")
        return bool(data.get("streams"))
    except (subprocess.SubprocessError, json.JSONDecodeError):
        return False


def run_ffmpeg(cmd: list[str]) -> int:
    print(f"  $ {' '.join(shlex.quote(c) for c in cmd)}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = proc.stderr.strip().splitlines()[-3:] if proc.stderr else []
        for line in tail:
            print(f"    ! {line}")
    return proc.returncode


def mute_one(src: Path, dst: Path, resize: str | None) -> bool:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if resize and resize in RESIZE_PRESETS:
        cmd = [
            "ffmpeg", "-y", "-i", str(src),
            "-vf", RESIZE_PRESETS[resize],
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-an",
            str(dst),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-i", str(src),
            "-c:v", "copy",
            "-an",
            str(dst),
        ]
    return run_ffmpeg(cmd) == 0


def extract_one(src: Path, dst: Path) -> bool:
    if not has_audio_track(src):
        print(f"  [skip] no audio track: {src.name}")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vn",
        "-c:a", "aac", "-b:a", "192k",
        str(dst),
    ]
    return run_ffmpeg(cmd) == 0


def process(
    input_path: Path,
    out_dir: Path,
    mode: str,
    resize: str | None,
) -> dict:
    videos = find_videos(input_path)
    if not videos:
        print(f"[process_audio] no videos found under {input_path}", file=sys.stderr)
        return {"total": 0, "muted": 0, "extracted": 0, "skipped": 0}

    out_dir.mkdir(parents=True, exist_ok=True)
    muted_dir = out_dir / "videos_muted"
    audio_dir = out_dir / "audio_ref"

    counts = {"total": len(videos), "muted": 0, "extracted": 0, "skipped": 0}

    for v in videos:
        rel_stem = v.stem
        platform = v.parent.name if v.parent != input_path else "unknown"
        print(f"[process_audio] {mode} | {platform}/{v.name}")

        if mode in ("mute", "split"):
            dst = muted_dir / platform / f"{rel_stem}.mp4"
            if mute_one(v, dst, resize):
                counts["muted"] += 1
            else:
                counts["skipped"] += 1

        if mode in ("extract", "split"):
            dst = audio_dir / platform / f"{rel_stem}.m4a"
            if extract_one(v, dst):
                counts["extracted"] += 1
            else:
                if mode == "extract":
                    counts["skipped"] += 1

    print(f"[process_audio] done. {counts}")
    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description="Mute / extract / split audio for v2a evaluation.")
    ap.add_argument("--input", required=True, help="single video file or directory containing videos")
    ap.add_argument("--mode", choices=["mute", "extract", "split"], default="split", help="default: split (mute + extract)")
    ap.add_argument("--out", default="./processed", help="output directory")
    ap.add_argument("--resize", choices=list(RESIZE_PRESETS.keys()), default=None,
                    help="resize muted video; only applies in mute/split mode")
    args = ap.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"[process_audio] input not found: {input_path}", file=sys.stderr)
        return 2

    out_dir = Path(args.out).expanduser().resolve()
    process(input_path, out_dir, args.mode, args.resize)
    return 0


if __name__ == "__main__":
    sys.exit(main())
