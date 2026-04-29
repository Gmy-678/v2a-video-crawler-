# v2a-video-crawler

A Cursor / Claude agent **skill** + a Python toolkit for preparing video evaluation sets for **video-to-audio (v2a)** models.

It does three things:

1. Designs an evaluation set across length / resolution / scene / audio-type dimensions ([test_set_design.md](test_set_design.md))
2. Crawls videos from major social platforms (YouTube, TikTok, Twitter/X, Instagram, B 站, 抖音, 小红书, 快手, 微博) ([platforms.md](platforms.md))
3. Mutes the video / extracts the original audio for use as model input + ground-truth reference

Designed to be **lightweight**: only `yt-dlp` and `ffmpeg`, no heavy ML deps.

## Quick start

```bash
pip install -r requirements.txt

brew install ffmpeg

cat > urls.txt <<EOF
# scene=dance, audio_type=music, length=short
https://www.youtube.com/shorts/xxx
# scene=daily_object, audio_type=sfx, length=ultra_short
https://www.bilibili.com/video/BVxxx
EOF

python scripts/pipeline.py --urls urls.txt --out ./eval_set
```

Output:

```
eval_set/
├── raw/             # original downloads
├── videos_muted/    # silent video, feed to v2a model
├── audio_ref/       # original audio, ground-truth reference
├── manifest.jsonl
└── probed.jsonl
```

## Use as a skill

This repo is shaped as a Cursor / Claude agent skill. To install for personal use:

```bash
ln -s "$(pwd)" ~/.agents/skills/v2a-video-crawler

ln -s "$(pwd)" ~/.cursor/skills/v2a-video-crawler
```

Once installed, an agent that supports skills will auto-trigger this on prompts like "帮我准备一份 v2a 评测视频集"、"批量下载视频并静音"、"video-to-audio model evaluation videos".

## Scripts

| Script | Purpose |
|---|---|
| [scripts/crawl.py](scripts/crawl.py) | Download via yt-dlp, single URL or batch from urls.txt |
| [scripts/process_audio.py](scripts/process_audio.py) | mute / extract / split audio with ffmpeg |
| [scripts/inspect.py](scripts/inspect.py) | ffprobe wrapper, filter and report |
| [scripts/pipeline.py](scripts/pipeline.py) | End-to-end: crawl → inspect → process |

Run any with `--help` for full options.

## Documents

- [SKILL.md](SKILL.md) — agent skill instructions
- [test_set_design.md](test_set_design.md) — evaluation set design methodology
- [platforms.md](platforms.md) — per-platform yt-dlp recipes
- [examples.md](examples.md) — end-to-end walkthroughs

## Requirements

- Python 3.9+
- `yt-dlp` (auto-installed via requirements.txt)
- `ffmpeg` and `ffprobe` (system install: `brew install ffmpeg` / `apt install ffmpeg`)
- For Chinese platforms (xiaohongshu / weibo / kuaishou): a logged-in Chrome / Firefox profile so `--cookies-from-browser` can pick up cookies

## Out of scope

- **Audio source separation** (vocals / BGM / SFX). This skill's "audio split" only separates the audio track from the video container. If you need source separation, look at demucs / spleeter as a separate step.
- **Live stream capture**. yt-dlp supports it but the recipes here target finished VODs.
- **DRM-protected content**. Not handled.

## License

MIT
