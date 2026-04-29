#!/usr/bin/env python3
"""End-to-end: download URLs -> probe -> mute + extract audio.

Reads a urls.txt and produces an evaluation-ready directory:

    <out>/
        raw/                     # downloaded originals (with audio)
        videos_muted/            # silent videos (model input)
        audio_ref/               # ground-truth audio
        manifest.jsonl           # crawl manifest with tags
        probed.jsonl             # full ffprobe output, per video
        failed.txt               # URLs that failed to download

Examples:
    python pipeline.py --urls urls.txt --out ./eval_set
    python pipeline.py --urls urls.txt --out ./eval_set --cookies-from-browser chrome
    python pipeline.py --urls urls.txt --out ./eval_set --resize 720p --filter "duration>3,duration<60"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import crawl
import inspect as inspect_mod
import process_audio


def main() -> int:
    ap = argparse.ArgumentParser(description="End-to-end pipeline: crawl -> inspect -> process_audio.")
    ap.add_argument("--urls", required=True, help="path to urls.txt")
    ap.add_argument("--out", default="./eval_set", help="output root directory")
    ap.add_argument("--cookies-from-browser", default=None, help="e.g. chrome / firefox / edge")
    ap.add_argument("--cookies", default=None, help="path to a Netscape cookies.txt file")
    ap.add_argument("--proxy", default=None, help="proxy URL")
    ap.add_argument("--format", dest="fmt", default=None, help="yt-dlp -f format string override")
    ap.add_argument("--clip", default=None, help="download only a section, e.g. 0:30")
    ap.add_argument("--sleep-min", type=float, default=1.0)
    ap.add_argument("--sleep-max", type=float, default=3.0)
    ap.add_argument("--resize", choices=list(process_audio.RESIZE_PRESETS.keys()), default=None,
                    help="resize muted videos to a target height")
    ap.add_argument("--filter", default=None,
                    help='post-download filter; e.g. "duration>3,duration<60,has_audio==true"')
    ap.add_argument("--skip-crawl", action="store_true", help="reuse existing raw/ directory; skip download")
    args = ap.parse_args()

    out_dir = Path(args.out).expanduser().resolve()
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    urls_path = Path(args.urls).expanduser().resolve()
    if not args.skip_crawl:
        if not urls_path.exists():
            print(f"[pipeline] urls file not found: {urls_path}", file=sys.stderr)
            return 2
        urls = crawl.parse_urls_file(urls_path)
        if not urls:
            print("[pipeline] urls file is empty", file=sys.stderr)
            return 2
        print(f"[pipeline] step 1/3 crawl ({len(urls)} URLs) -> {raw_dir}")
        crawl.crawl(urls, raw_dir, args.cookies_from_browser, args.cookies, args.proxy,
                    args.fmt, args.clip, args.sleep_min, args.sleep_max)
    else:
        print(f"[pipeline] step 1/3 SKIPPED (--skip-crawl); using existing {raw_dir}")

    print(f"[pipeline] step 2/3 inspect")
    videos = inspect_mod.find_videos(raw_dir)
    if not videos:
        print("[pipeline] no videos under raw/, abort", file=sys.stderr)
        return 1

    filters = inspect_mod.parse_filters(args.filter) if args.filter else []
    items: list[dict] = []
    for v in videos:
        info = inspect_mod.probe(v)
        if filters and not inspect_mod.apply_filters(info, filters):
            continue
        items.append(info)

    probed_path = out_dir / "probed.jsonl"
    with probed_path.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"[pipeline] probed {len(items)}/{len(videos)} videos -> {probed_path}")

    if filters:
        kept_paths = {Path(it["path"]).resolve() for it in items}
        process_targets_dir = out_dir / "_filtered_links"
        if process_targets_dir.exists():
            for p in process_targets_dir.rglob("*"):
                if p.is_symlink() or p.is_file():
                    p.unlink()
        process_targets_dir.mkdir(parents=True, exist_ok=True)
        for src in kept_paths:
            link = process_targets_dir / src.parent.name / src.name
            link.parent.mkdir(parents=True, exist_ok=True)
            try:
                link.symlink_to(src)
            except OSError:
                import shutil
                shutil.copy2(src, link)
        process_input = process_targets_dir
    else:
        process_input = raw_dir

    print(f"[pipeline] step 3/3 process_audio (mode=split) -> {out_dir}")
    process_audio.process(process_input, out_dir, mode="split", resize=args.resize)

    inspect_mod.report(items)
    print(f"\n[pipeline] DONE. eval set ready at {out_dir}")
    print(f"  videos_muted/  -> v2a model input")
    print(f"  audio_ref/     -> ground-truth audio")
    print(f"  manifest.jsonl -> crawl manifest with tags")
    print(f"  probed.jsonl   -> per-video probe info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
