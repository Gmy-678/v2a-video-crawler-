# 端到端示例

## 场景 1：从零搭建一个 100 条的标准评测集

### 1. 设计采样矩阵

按 [test_set_design.md](test_set_design.md) 的方法，决定要覆盖的 scene 和 length 分布。这次我们要：

- 总量 100 条
- 音乐型 50 条 / 音效型 50 条
- 音乐型覆盖 5 个细分场景（各 10 条），音效型覆盖 5 个细分场景（各 10 条）
- 每个 scene 内部按 length 分布：超短 1、短 4、中 3、长 2

### 2. 写 urls.txt

```
# === 音乐型：dance ===
# scene=dance, audio_type=music, length=ultra_short
https://www.tiktok.com/@xxx/video/yyy
# scene=dance, audio_type=music, length=short
https://www.youtube.com/shorts/zzz
# scene=dance, audio_type=music, length=short
https://www.bilibili.com/video/BVxxx

# === 音效型：daily_object ===
# scene=daily_object, audio_type=sfx, length=ultra_short
https://www.youtube.com/watch?v=footsteps_demo
# scene=daily_object, audio_type=sfx, length=short
https://www.bilibili.com/video/BVyyy

# ... 后续 90+ 行省略 ...
```

注释里的 `scene=`、`audio_type=`、`length=` 标签会被 `crawl.py` 解析进 `manifest.jsonl`，事后做分组分析很方便。

### 3. 跑流水线

```bash
cd v2a-video-crawler

pip install -r requirements.txt

python scripts/pipeline.py \
  --urls urls.txt \
  --out ./eval_set_v1 \
  --cookies-from-browser chrome \
  --filter "duration>=2,duration<=70,has_audio==true"
```

跑完后检查目录：

```
eval_set_v1/
├── raw/
│   ├── youtube/
│   ├── tiktok/
│   ├── bilibili/
│   └── ...
├── videos_muted/        # 喂给 v2a 模型的输入
│   ├── youtube/
│   └── ...
├── audio_ref/           # ground-truth 音频
│   ├── youtube/
│   └── ...
├── manifest.jsonl       # 含 url、平台、id、tags
├── probed.jsonl         # 每条视频的完整 ffprobe
├── failed.txt           # 下载失败的 URL
```

### 4. 体检

```bash
python scripts/inspect.py --input ./eval_set_v1/raw --report
```

输出：

```
=== inspect report: 98 videos ===

audio: has=98 no=0

length:
  short(3-10s)              42
  medium(10-30s)            28
  ultra_short(<=3s)         12
  long(30-60s)              16

resolution:
  1080p                     45
  720p                      30
  vertical_9:16             18
  low(<=480p)                5

bitrate:
  mid(1-5Mbps)              60
  low(<1Mbps)               25
  high(>=5Mbps)             13

platform:
  youtube                   45
  bilibili                  20
  tiktok                    18
  douyin                    15
```

如果某档分布过低，针对性补抓；2 条失败的看 `failed.txt` 决定是补抓还是从清单剔除。

### 5. 喂给 v2a 模型

`videos_muted/` 下的 mp4 直接作为 v2a 模型输入。生成的音频跟 `audio_ref/` 同名文件配对，做 metric（FAD、CLAP、人评等）。

---

## 场景 2：单条 URL 快速试一下

```bash
python scripts/crawl.py --url "https://www.youtube.com/watch?v=xxx" --out ./tmp
python scripts/process_audio.py --input ./tmp --mode split --out ./tmp_processed
```

跑完后 `./tmp_processed/videos_muted/youtube/xxx.mp4` 就是静音版。

---

## 场景 3：只要静音视频，不要原音

如果你已经有自己的 ground-truth 流程，只需要静音视频：

```bash
python scripts/process_audio.py --input ./raw_videos --mode mute --out ./muted
```

---

## 场景 4：复用已下载的视频，只重跑音频处理

```bash
python scripts/pipeline.py --urls urls.txt --out ./eval_set_v1 --skip-crawl
```

会跳过下载步骤，直接对 `./eval_set_v1/raw/` 下已有的视频做音频处理和探针报告。改 `--resize` 重新生成不同分辨率的版本时很有用。

---

## 场景 5：国内平台爬不动

最常见排查顺序：

```bash
pip install -U yt-dlp

yt-dlp --cookies-from-browser chrome "https://www.xiaohongshu.com/explore/xxx"

python scripts/crawl.py --urls urls.txt --out ./raw \
  --cookies-from-browser chrome \
  --proxy http://127.0.0.1:7890
```

如果还是不行，对应平台的视频先在浏览器手工下载，把 mp4 文件按 `<out>/raw/<platform>/<id>.mp4` 的命名塞进去，然后 `pipeline.py --skip-crawl` 跑后续。

---

## 场景 6：批量裁剪到统一时长（如 10 秒）

`crawl.py --clip 0:10` 在下载时只取前 10 秒：

```bash
python scripts/crawl.py --urls urls.txt --out ./raw_10s --clip 0:10
```

如果是对已有视频做裁剪，直接 ffmpeg：

```bash
for f in raw/*/*.mp4; do
  out="raw_10s/$(basename $(dirname $f))/$(basename $f)"
  mkdir -p "$(dirname $out)"
  ffmpeg -y -i "$f" -t 10 -c copy "$out"
done
```

---

## 场景 7：评测后做错题分析

`manifest.jsonl` + `probed.jsonl` 配合 jq 用：

```bash
jq -c 'select(.tags.audio_type=="sfx" and .tags.scene=="impact")' \
  eval_set_v1/manifest.jsonl

jq -c 'select(.duration > 30)' eval_set_v1/probed.jsonl | wc -l
```

把模型打分结果也写成 jsonl，按 video_id join 这两份元数据，就能按 scene/length 维度切片看模型短板。
