#!/usr/bin/env python3
"""Probe video files via ffprobe; report or filter by metadata.

Examples:
    python inspect.py --input ./eval_set/raw --report
    python inspect.py --input ./eval_set/raw --filter "duration>3,duration<60" --jsonl probed.jsonl
    python inspect.py --input video.mp4
"""
from __future__ import annotations

import argparse
import json
import operator
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable


VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".flv"}

OPS: dict[str, Callable[[Any, Any], bool]] = {
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
    "==": operator.eq,
    "!=": operator.ne,
    "=": operator.eq,
}

FILTER_RE = re.compile(r"^([a-zA-Z_]+)\s*(>=|<=|==|!=|>|<|=)\s*(.+)$")


def find_videos(input_path: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path] if input_path.suffix.lower() in VIDEO_EXTS else []
    if not input_path.is_dir():
        return []
    return sorted(p for p in input_path.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS)


def probe(video: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        data = json.loads(proc.stdout or "{}")
    except (subprocess.SubprocessError, json.JSONDecodeError) as e:
        return {"path": str(video), "error": str(e)}

    streams = data.get("streams", [])
    fmt = data.get("format", {})
    vstream = next((s for s in streams if s.get("codec_type") == "video"), {})
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = float(fmt.get("duration", 0)) if fmt.get("duration") else 0.0
    size_bytes = int(fmt.get("size", 0)) if fmt.get("size") else 0
    bitrate = int(fmt.get("bit_rate", 0)) if fmt.get("bit_rate") else 0

    width = int(vstream.get("width", 0)) if vstream else 0
    height = int(vstream.get("height", 0)) if vstream else 0

    return {
        "path": str(video),
        "filename": video.name,
        "platform": video.parent.name,
        "duration": round(duration, 2),
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / 1024 / 1024, 2),
        "bitrate_kbps": round(bitrate / 1000, 1),
        "width": width,
        "height": height,
        "resolution": f"{width}x{height}" if width else "unknown",
        "is_vertical": height > width if width and height else False,
        "vcodec": vstream.get("codec_name", "unknown"),
        "has_audio": astream is not None,
        "acodec": astream.get("codec_name") if astream else None,
    }


def coerce(value: str) -> Any:
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    return value


def parse_filters(expr: str) -> list[tuple[str, Callable, Any]]:
    filters: list[tuple[str, Callable, Any]] = []
    for clause in expr.split(","):
        clause = clause.strip()
        if not clause:
            continue
        m = FILTER_RE.match(clause)
        if not m:
            raise ValueError(f"bad filter clause: {clause!r}")
        key, op, val = m.group(1), m.group(2), m.group(3).strip()
        filters.append((key, OPS[op], coerce(val)))
    return filters


def apply_filters(item: dict, filters: list[tuple[str, Callable, Any]]) -> bool:
    for key, op, val in filters:
        if key not in item:
            return False
        try:
            if not op(item[key], val):
                return False
        except TypeError:
            return False
    return True


def length_bucket(duration: float) -> str:
    if duration <= 3:
        return "ultra_short(<=3s)"
    if duration <= 10:
        return "short(3-10s)"
    if duration <= 30:
        return "medium(10-30s)"
    if duration <= 60:
        return "long(30-60s)"
    return "ultra_long(>60s)"


def resolution_bucket(height: int, is_vertical: bool) -> str:
    if is_vertical:
        return "vertical_9:16"
    if height <= 480:
        return "low(<=480p)"
    if height <= 720:
        return "720p"
    if height <= 1080:
        return "1080p"
    if height <= 1440:
        return "1440p"
    return "4K+"


def bitrate_bucket(kbps: float) -> str:
    if kbps < 1000:
        return "low(<1Mbps)"
    if kbps < 5000:
        return "mid(1-5Mbps)"
    return "high(>=5Mbps)"


def report(items: list[dict]) -> None:
    if not items:
        print("[inspect] no items")
        return
    print(f"\n=== inspect report: {len(items)} videos ===\n")
    counts = {"total": len(items)}
    has_audio = sum(1 for x in items if x.get("has_audio"))
    counts["has_audio"] = has_audio
    counts["no_audio"] = len(items) - has_audio
    print(f"audio: has={has_audio} no={len(items) - has_audio}")

    bucket_count: dict[str, dict[str, int]] = {"length": {}, "resolution": {}, "bitrate": {}, "platform": {}}
    for it in items:
        b = length_bucket(it.get("duration", 0))
        bucket_count["length"][b] = bucket_count["length"].get(b, 0) + 1
        b = resolution_bucket(it.get("height", 0), it.get("is_vertical", False))
        bucket_count["resolution"][b] = bucket_count["resolution"].get(b, 0) + 1
        b = bitrate_bucket(it.get("bitrate_kbps", 0))
        bucket_count["bitrate"][b] = bucket_count["bitrate"].get(b, 0) + 1
        p = it.get("platform", "unknown")
        bucket_count["platform"][p] = bucket_count["platform"].get(p, 0) + 1

    for dim, dist in bucket_count.items():
        print(f"\n{dim}:")
        for k, v in sorted(dist.items(), key=lambda x: -x[1]):
            print(f"  {k:<25s} {v}")
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description="Probe video files; report or filter.")
    ap.add_argument("--input", required=True, help="single file or directory of videos")
    ap.add_argument("--filter", default=None,
                    help='comma-separated clauses; e.g. "duration>3,duration<60,has_audio==true"')
    ap.add_argument("--report", action="store_true", help="print distribution summary")
    ap.add_argument("--jsonl", default=None, help="write per-video probe to this jsonl path")
    args = ap.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"[inspect] not found: {input_path}", file=sys.stderr)
        return 2

    videos = find_videos(input_path)
    if not videos:
        print(f"[inspect] no videos under {input_path}", file=sys.stderr)
        return 1

    filters = parse_filters(args.filter) if args.filter else []

    items: list[dict] = []
    for v in videos:
        info = probe(v)
        if filters and not apply_filters(info, filters):
            continue
        items.append(info)
        print(f"  {info.get('filename', v.name):<40s} dur={info.get('duration')}s "
              f"{info.get('resolution')} {info.get('bitrate_kbps')}kbps "
              f"audio={info.get('has_audio')}")

    if args.jsonl:
        out = Path(args.jsonl).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        print(f"[inspect] wrote {len(items)} entries to {out}")

    if args.report:
        report(items)

    return 0


if __name__ == "__main__":
    sys.exit(main())
