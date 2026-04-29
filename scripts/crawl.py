#!/usr/bin/env python3
"""Download videos from social media platforms via yt-dlp.

Reads a single URL or a urls.txt file, downloads each video, and writes a
manifest.jsonl entry per successful download. Failed URLs go to failed.txt.

Examples:
    python crawl.py --url https://www.youtube.com/watch?v=xxx --out ./raw
    python crawl.py --urls urls.txt --out ./raw --cookies-from-browser chrome
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterable


PLATFORM_PATTERNS = [
    ("youtube", re.compile(r"(youtube\.com|youtu\.be)", re.I)),
    ("tiktok", re.compile(r"tiktok\.com", re.I)),
    ("twitter", re.compile(r"(twitter\.com|x\.com)", re.I)),
    ("instagram", re.compile(r"instagram\.com", re.I)),
    ("bilibili", re.compile(r"(bilibili\.com|b23\.tv)", re.I)),
    ("douyin", re.compile(r"(douyin\.com|v\.douyin\.com|iesdouyin)", re.I)),
    ("kuaishou", re.compile(r"(kuaishou\.com|kwai\.com|gifshow)", re.I)),
    ("xiaohongshu", re.compile(r"(xiaohongshu\.com|xhslink)", re.I)),
    ("weibo", re.compile(r"(weibo\.com|weibo\.cn)", re.I)),
]


def detect_platform(url: str) -> str:
    for name, pat in PLATFORM_PATTERNS:
        if pat.search(url):
            return name
    return "other"


def parse_urls_file(path: Path) -> list[tuple[str, dict]]:
    """Parse urls.txt. Each line is either a URL, a comment (#...), or blank.

    Comments immediately preceding a URL are treated as tag annotations,
    e.g. "# scene=dance, audio_type=music, length=short".
    """
    items: list[tuple[str, dict]] = []
    pending_tags: dict = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            pending_tags = {}
            continue
        if line.startswith("#"):
            tag_str = line.lstrip("#").strip()
            for part in re.split(r"[,;]+", tag_str):
                if "=" in part:
                    k, v = part.split("=", 1)
                    pending_tags[k.strip()] = v.strip()
            continue
        items.append((line, pending_tags))
        pending_tags = {}
    return items


def build_ytdlp_cmd(
    url: str,
    out_dir: Path,
    platform: str,
    cookies_from_browser: str | None,
    cookies_file: str | None,
    proxy: str | None,
    fmt: str | None,
    clip: str | None,
) -> list[str]:
    if fmt is None:
        if platform in ("youtube", "bilibili"):
            fmt = "bv*[height<=1080]+ba/b"
        else:
            fmt = "b"

    target = out_dir / platform
    target.mkdir(parents=True, exist_ok=True)

    cmd = [
        "yt-dlp",
        "-f", fmt,
        "--merge-output-format", "mp4",
        "--write-info-json",
        "--no-progress",
        "--retries", "3",
        "--fragment-retries", "3",
        "-o", str(target / "%(id)s.%(ext)s"),
    ]
    if cookies_from_browser:
        cmd += ["--cookies-from-browser", cookies_from_browser]
    if cookies_file:
        cmd += ["--cookies", cookies_file]
    if proxy:
        cmd += ["--proxy", proxy]
    if clip:
        cmd += ["--download-sections", f"*{clip}"]
    if platform in ("kuaishou", "xiaohongshu", "weibo"):
        cmd += [
            "--user-agent",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
        ]
    cmd.append(url)
    return cmd


def run_cmd(cmd: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def find_downloaded(out_dir: Path, platform: str, video_id: str) -> Path | None:
    candidates = list((out_dir / platform).glob(f"{video_id}.*"))
    videos = [p for p in candidates if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}]
    if videos:
        return videos[0]
    return None


def fetch_metadata(url: str, cookies_from_browser: str | None) -> dict | None:
    cmd = ["yt-dlp", "-J", "--no-warnings", "--skip-download"]
    if cookies_from_browser:
        cmd += ["--cookies-from-browser", cookies_from_browser]
    cmd.append(url)
    rc, stdout, _ = run_cmd(cmd)
    if rc != 0:
        return None
    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        return None


def download_one(
    url: str,
    tags: dict,
    out_dir: Path,
    cookies_from_browser: str | None,
    cookies_file: str | None,
    proxy: str | None,
    fmt: str | None,
    clip: str | None,
) -> dict:
    platform = detect_platform(url)
    cmd = build_ytdlp_cmd(url, out_dir, platform, cookies_from_browser, cookies_file, proxy, fmt, clip)
    print(f"[crawl] {platform} | {url}")
    print(f"        $ {' '.join(shlex.quote(c) for c in cmd)}")
    rc, stdout, stderr = run_cmd(cmd)
    if rc != 0:
        print(f"[crawl] FAILED rc={rc}")
        if stderr.strip():
            print(stderr.strip().splitlines()[-1])
        return {"url": url, "platform": platform, "status": "failed", "error": stderr.strip().splitlines()[-1] if stderr.strip() else "unknown", "tags": tags}

    video_id = None
    for line in stdout.splitlines():
        m = re.search(r"\[download\] Destination: .*[\\/]([^\\/]+)\.[a-zA-Z0-9]+$", line)
        if m:
            video_id = m.group(1)
            break
    if video_id is None:
        meta = fetch_metadata(url, cookies_from_browser)
        if meta:
            video_id = meta.get("id")

    local_path = None
    if video_id:
        p = find_downloaded(out_dir, platform, video_id)
        if p:
            local_path = str(p.resolve())

    if not local_path:
        videos = sorted((out_dir / platform).glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
        if videos:
            local_path = str(videos[0].resolve())
            video_id = videos[0].stem

    return {
        "url": url,
        "platform": platform,
        "id": video_id,
        "local_path": local_path,
        "status": "ok" if local_path else "unknown",
        "tags": tags,
    }


def crawl(
    urls: Iterable[tuple[str, dict]],
    out_dir: Path,
    cookies_from_browser: str | None,
    cookies_file: str | None,
    proxy: str | None,
    fmt: str | None,
    clip: str | None,
    sleep_min: float,
    sleep_max: float,
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.jsonl"
    failed_path = out_dir / "failed.txt"
    ok = 0
    fail = 0
    with manifest_path.open("a", encoding="utf-8") as fmanifest, failed_path.open("a", encoding="utf-8") as ffail:
        for i, (url, tags) in enumerate(urls):
            if i > 0:
                delay = random.uniform(sleep_min, sleep_max)
                time.sleep(delay)
            entry = download_one(url, tags, out_dir, cookies_from_browser, cookies_file, proxy, fmt, clip)
            fmanifest.write(json.dumps(entry, ensure_ascii=False) + "\n")
            fmanifest.flush()
            if entry.get("status") == "ok":
                ok += 1
            else:
                fail += 1
                ffail.write(url + "\n")
                ffail.flush()
    print(f"[crawl] done. ok={ok} failed={fail} manifest={manifest_path}")
    return manifest_path, failed_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Download videos from social media via yt-dlp.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="single URL to download")
    src.add_argument("--urls", help="path to urls.txt (one URL per line, # comments allowed)")
    ap.add_argument("--out", default="./raw", help="output directory (default: ./raw)")
    ap.add_argument("--cookies-from-browser", default=None, help="e.g. chrome / firefox / edge / safari")
    ap.add_argument("--cookies", default=None, help="path to a Netscape cookies.txt file")
    ap.add_argument("--proxy", default=None, help="proxy URL, e.g. http://127.0.0.1:7890")
    ap.add_argument("--format", dest="fmt", default=None, help="yt-dlp -f format string (override per-platform default)")
    ap.add_argument("--clip", default=None, help="download only a section, e.g. 0:30 or 5:00-5:30")
    ap.add_argument("--sleep-min", type=float, default=1.0, help="min sleep between downloads (sec)")
    ap.add_argument("--sleep-max", type=float, default=3.0, help="max sleep between downloads (sec)")
    args = ap.parse_args()

    out_dir = Path(args.out).expanduser().resolve()

    if args.url:
        urls = [(args.url, {})]
    else:
        urls_path = Path(args.urls).expanduser().resolve()
        if not urls_path.exists():
            print(f"[crawl] urls file not found: {urls_path}", file=sys.stderr)
            return 2
        urls = parse_urls_file(urls_path)
        if not urls:
            print("[crawl] urls file is empty", file=sys.stderr)
            return 2

    crawl(urls, out_dir, args.cookies_from_browser, args.cookies, args.proxy, args.fmt, args.clip, args.sleep_min, args.sleep_max)
    return 0


if __name__ == "__main__":
    sys.exit(main())
