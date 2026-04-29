---
name: v2a-video-crawler
description: |
  为 v2a (video-to-audio) 模型评测准备测试视频的工作流。涵盖评测题目设计原则（length/size/resolution/scene 四维采样矩阵、音乐型/音效型双场景簇）、多平台视频爬取（YouTube、TikTok、Twitter/X、Instagram、B 站、抖音、小红书、快手、微博）、以及音频静音/原音提取/分离三种处理模式。
  当用户需要为 v2a 模型做评测、video-to-audio 模型测试、Foley/视频音效生成评估、批量获取测试视频、需要静音视频做模型输入、需要从社交媒体下载视频并处理音频时使用。
  触发词包括但不限于：v2a、video-to-audio、视频转音频、视频生成音频、视频配乐、视频音效生成、Foley、video sound、爬取视频、批量下视频、yt-dlp、视频静音、提取原音、音视频分离、评测视频、测试集视频、评测题目、评测集设计。
  也适用于用户丢一个 url 或 urls.txt 说"帮我下下来并静音"、"按这个清单准备评测视频"的场景。
  不要用于纯音乐生成模型评测（如 ACE-Step、Suno）、纯 TTS 评测、不涉及视频源的场景。
---

# v2a 视频爬取 Skill

为 v2a 模型评测的视频获取与预处理流水线。一头吃 URL 清单，一头吐出可直接喂给 v2a 模型的静音视频集 + 用作 ground-truth 的原音轨集。

## 何时使用

满足以下任一条件就触发本 skill：

- 用户要做 v2a / video-to-audio / Foley / 视频音效生成模型的评测
- 用户需要批量从社交媒体爬取视频
- 用户已有 URL 清单，要做"下载 → 静音 → 配套保留原音"的预处理
- 用户问"评测视频怎么设计"、"测试集要多少条"、"覆盖哪些场景"

## 完整工作流（三步）

每次任务严格按这三步走，不要跳。

### Step 1：评测题目设计 — 生成 URL 清单

按四维矩阵采样，组合出 30-100 条候选视频。维度速览：

| 维度 | 取值 |
|---|---|
| length | 超短≤3s / 短 3-10s / 中 10-30s / 长 30-60s / 超长>60s |
| resolution | 480p / 720p / 1080p / 2K+ / 竖屏 9:16 |
| 码率 | 低（移动端典型）/ 中 / 高（影视级） |
| audio_type | 音乐型 / 音效型（必须 1:1 切分） |
| scene 簇 | 见下文 |

**音乐型场景**：舞蹈/MV、风景航拍、Vlog 节奏剪辑、运动燃向、情绪叙事
**音效型场景**：日常物体交互、自然声、动物、交通工具、烹饪/工具操作、运动撞击、人群环境音、明显前景动作

每个细分场景至少 3 条。详细矩阵和采样建议见 [test_set_design.md](test_set_design.md)。

输出：`urls.txt`，每行一个 URL，可加 `# 注释` 标记场景标签。例：

```
# scene=dance, audio_type=music, length=short
https://www.youtube.com/watch?v=xxx
# scene=footsteps, audio_type=sfx, length=ultra_short
https://www.bilibili.com/video/BVxxx
```

### Step 2：跑流水线 — 下载并预处理

主入口是 `scripts/pipeline.py`，一条命令搞定下载、探针、静音、原音提取：

```bash
python scripts/pipeline.py --urls urls.txt --out ./eval_set
```

产出目录结构：

```
eval_set/
├── raw/              # yt-dlp 原始下载（合并好的 mp4）
├── videos_muted/     # 静音视频，v2a 模型输入
├── audio_ref/        # 原始音轨，作 ground-truth 参考
└── manifest.jsonl    # 每条视频的元数据：URL、平台、id、时长、分辨率、有无音轨、本地路径
```

如果只想做某一步，分别用：

- `scripts/crawl.py --urls urls.txt --out ./raw` 只下载
- `scripts/process_audio.py --input ./raw --mode split --out ./eval_set` 只做音频处理
- `scripts/inspect.py --input ./eval_set --filter "duration>3,duration<60"` 探针 + 筛选

### Step 3：交付前体检

跑 inspect 校验全集是否符合评测要求：

```bash
python scripts/inspect.py --input ./eval_set/raw --report
```

会输出每条视频的时长、分辨率、码率、音轨情况，并给出全集分布统计。检查项：

- length 各档位都覆盖到了吗？
- 音乐型/音效型 1:1 了吗？
- 有没有缺音轨的（缺音轨意味着拿不到 ground-truth，应剔除或重抓）？
- 分辨率和码率分布是否符合 [test_set_design.md](test_set_design.md) 的目标比例？

## 平台选择决策表

直接照表抓，不要每次重新摸索。详细 yt-dlp format 字符串和 cookies 注意事项见 [platforms.md](platforms.md)。

| 平台 | yt-dlp 支持 | 推荐做法 |
|---|---|---|
| YouTube | 完美 | 默认参数即可 |
| TikTok | 完美 | 默认参数即可 |
| Twitter/X | 完美 | 默认参数即可 |
| Instagram | 公开帖完美，私帖需 cookies | `--cookies-from-browser chrome` |
| B 站 (bilibili) | 完美 | 默认参数即可，长视频建议指定 format |
| 抖音 (douyin) | 短链完美，长链偶尔失败 | 失败时换分享短链 v.douyin.com |
| 小红书 (xiaohongshu) | 弱支持 | `--cookies-from-browser` + UA 伪装；失败时手工下载 |
| 微博 (weibo) | 弱支持 | 同上 |
| 快手 (kuaishou) | 弱支持 | 同上 |

## 音频处理决策

`scripts/process_audio.py` 支持三种 mode，各场景选什么：

| 场景 | mode | 产物 |
|---|---|---|
| 评测主流程（默认）| `split` | 静音视频 + 原音 m4a，两套文件配对 |
| 只要 v2a 模型输入 | `mute` | 静音视频 |
| 只要 ground-truth 参考 | `extract` | 原音 m4a |

**注意**：v2a 评测里的"音频分离"在 99% 的情况下指的是"分离音轨和视频轨"（ffmpeg 一行命令），不是"分离人声/BGM/SFX"（那是源分离，需要 demucs 等模型，本 skill 不覆盖）。如果用户明确要源分离，提示他这是 out of scope，建议另外接 demucs。

## 前置依赖

运行前确认：

- `yt-dlp` 已安装：`pip install -U yt-dlp` 或 `brew install yt-dlp`
- `ffmpeg` 已安装：`brew install ffmpeg`（macOS）或 `apt install ffmpeg`（Linux）
- `ffprobe` 跟 ffmpeg 一起来的，不用单独装
- 国内平台爬取建议先在浏览器登录目标平台，脚本通过 `--cookies-from-browser` 复用登录态

## 反爬 & 速率

- 默认每条视频间隔 1-3 秒随机 sleep（pipeline 内置）
- 大批量任务（>50 条）建议分批跑，每批之间停几分钟
- 失败的 URL 写入 `failed.txt`，结束后逐条人工重试（一般是 cookies 过期或地区限制）
- 不要为了速度而并发，社交媒体的反爬阈值比想象中低

## 常见问题

- **下下来没声音**：原视频可能就是无声的（如静默 vlog），用 inspect.py 检查 `has_audio=false` 的条目，从评测集剔除（v2a 没有 ground-truth 就没法评分）
- **视频太长想截取**：在 `crawl.py` 加 `--clip 0:30` 参数（仅下前 30 秒），ffmpeg 二次裁剪也行
- **分辨率不一致**：v2a 模型一般会内部 resize，但如果要严格控制，用 `scripts/process_audio.py --resize 720p` 统一
- **国内平台 yt-dlp 抓不到**：先 `yt-dlp -U` 升到最新版，再不行就 `--cookies-from-browser`，最后兜底是手工下载塞进 `raw/` 目录，让 pipeline 跳过下载步骤

详细端到端示例见 [examples.md](examples.md)。

## 自检 checklist

交付评测视频集前，逐项确认：

- [ ] urls.txt 按四维矩阵采样，不是随手凑数
- [ ] 音乐型 / 音效型条数 1:1（±10% 内）
- [ ] 每个细分 scene 至少 3 条
- [ ] 长度覆盖至少 3 个档位（避免全是短视频）
- [ ] manifest.jsonl 完整，每条记录都有 has_audio 字段
- [ ] videos_muted/ 和 audio_ref/ 文件一一对应（数量相等）
- [ ] failed.txt 已逐条处理，要么补抓要么从清单剔除
- [ ] 没有版权高风险内容（最新院线电影、付费内容），避免评测结果发布时引麻烦
