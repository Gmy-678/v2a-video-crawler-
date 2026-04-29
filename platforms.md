# 平台支持矩阵

按平台 → 推荐 yt-dlp format → 注意事项三列。命令里用到的占位符 `<URL>` 替换成实际链接。

## 总览

| 平台 | yt-dlp 支持等级 | 推荐 format 字符串 | 是否需要 cookies |
|---|---|---|---|
| YouTube | A | `bv*[height<=1080]+ba/b` | 否（地区限制视频需要） |
| TikTok | A | `b` | 否 |
| Twitter/X | A | `b` | 否（私号需要） |
| Instagram | B | `b` | 私帖/Story/Reels Saved 需要 |
| B 站 (bilibili) | A | `bv*[height<=1080]+ba/b` | 否（4K/会员视频需要） |
| 抖音 (douyin) | B | `b` | 否（部分长视频需要） |
| 快手 (kuaishou) | C | `b` | 强烈建议 |
| 小红书 (xiaohongshu) | C | `b` | 强烈建议 |
| 微博 (weibo) | C | `b` | 强烈建议 |

支持等级说明：
- **A**：默认参数 99% 能下，无需特殊处理
- **B**：默认参数大部分能下，偶尔失败时换分享短链或加 cookies
- **C**：默认参数失败率高，必须配合 cookies 和 UA 伪装

## 各平台细则

### YouTube

```bash
yt-dlp -f "bv*[height<=1080]+ba/b" --merge-output-format mp4 \
  --write-info-json -o "%(id)s.%(ext)s" <URL>
```

- 限制 1080p 防止下到 8K 这种过大文件，码率维度可以靠 height 间接控制
- `--write-info-json` 会写一份元数据 JSON 旁边，含原始描述、标签、上传时间，建模时有用
- 受地理限制：加 `--geo-bypass` 或者用代理
- Shorts 链接和普通视频链接 yt-dlp 都识别

### TikTok

```bash
yt-dlp -f "b" -o "%(id)s.%(ext)s" <URL>
```

- 国际版 tiktok.com 直接抓
- 注意区分国际版 (tiktok.com) 和国内版抖音 (douyin.com)，URL 不一样

### Twitter/X

```bash
yt-dlp -f "b" -o "%(id)s.%(ext)s" <URL>
```

- 视频帖直接抓
- 私密账号视频要 `--cookies-from-browser chrome`
- 多视频帖默认下第一个，加 `--playlist-items` 选择

### Instagram

```bash
yt-dlp --cookies-from-browser chrome -f "b" -o "%(id)s.%(ext)s" <URL>
```

- Reels 链接 yt-dlp 直接支持
- IGTV 已废弃但旧链接还能下
- Story 必须登录态
- IG 反爬偶尔抽风，失败的话隔几小时再试

### B 站 (bilibili)

```bash
yt-dlp -f "bv*[height<=1080]+ba/b" --merge-output-format mp4 \
  -o "%(id)s.%(ext)s" <URL>
```

- 短链（b23.tv）和长链（bilibili.com/video/BVxxx）都识别
- 4K 和大会员专享视频要登录态
- 番剧（bangumi）链接也支持但版权风险高，评测时不建议用

### 抖音 (douyin)

```bash
yt-dlp -f "b" -o "%(id)s.%(ext)s" <URL>
```

- 优先用分享短链 `https://v.douyin.com/xxxx/`，成功率最高
- 完整链接 `https://www.douyin.com/video/xxx` 偶尔下不到，换短链试
- 直播切片不支持，只支持已发布视频
- 被屏蔽时升级 yt-dlp：`pip install -U yt-dlp`

### 快手 (kuaishou)

```bash
yt-dlp --cookies-from-browser chrome \
  --user-agent "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15" \
  -f "b" -o "%(id)s.%(ext)s" <URL>
```

- yt-dlp 对快手支持较弱，经常需要伪装移动端 UA
- 失败率仍较高，准备好手工兜底（浏览器右键存视频）

### 小红书 (xiaohongshu)

```bash
yt-dlp --cookies-from-browser chrome -f "b" -o "%(id)s.%(ext)s" <URL>
```

- yt-dlp 较新版本（2024+）才有支持，老版本必失败，先 `yt-dlp -U`
- 必须登录态，cookies 过期就再登一次浏览器
- 失败时考虑用第三方下载站（如 xhsdownload）作兜底，本 skill 不直接集成

### 微博 (weibo)

```bash
yt-dlp --cookies-from-browser chrome -f "b" -o "%(id)s.%(ext)s" <URL>
```

- 微博视频链接形如 `https://weibo.com/tv/show/xxx` 或 `https://video.weibo.com/show?fid=xxx`
- yt-dlp 支持有限，失败率较高
- 可以考虑专用工具 `weibo-spider` 兜底

## Cookies 获取的两种方式

### 方式 1：从浏览器自动读取（推荐）

```bash
yt-dlp --cookies-from-browser chrome <URL>
# 或 firefox / edge / safari
```

- 提前在浏览器登录目标平台
- yt-dlp 直接读浏览器的 cookie 数据库，不需要手工导出
- 优点：方便、自动同步登录态变化
- 缺点：需要 yt-dlp 有读取浏览器 profile 的权限，macOS 上 Safari 偶尔有权限问题

### 方式 2：手工导出 cookies.txt

```bash
yt-dlp --cookies cookies.txt <URL>
```

- 用浏览器扩展（如 "Get cookies.txt LOCALLY"）导出 Netscape 格式的 cookies.txt
- 优点：可以放服务器上跑、可分享给其他工具复用
- 缺点：cookies 过期了要手工重新导出

## 通用反爬建议

- **限速**：默认 pipeline 每条间隔 1-3 秒随机 sleep，不要为了快而调小
- **批量分批**：超过 50 条时建议分 3-5 批跑，每批之间停 5 分钟以上
- **失败重试**：yt-dlp 内置 `--retries 3`，pipeline 已默认开启
- **IP 风险**：大量爬国内平台时本地 IP 可能被风控，必要时用代理（`--proxy http://xxx`）
- **不要并发**：社交平台对单 IP 并发请求容忍度极低，串行最稳

## 故障排查速查

| 症状 | 大概率原因 | 解决 |
|---|---|---|
| `Unsupported URL` | yt-dlp 版本太旧 | `pip install -U yt-dlp` |
| `403 Forbidden` | 缺 cookies 或 IP 被限 | 加 `--cookies-from-browser`，换网络 |
| `HTTP Error 429` | 触发限速 | 间隔加大，或换 IP |
| 下载完打开是空文件 | 合并失败，多半是 ffmpeg 没装 | 装 ffmpeg |
| 下到的视频没有音轨 | 原视频就无声 / 选错 format | 用 `-f "bv*+ba"` 强制要求音轨 |
| 国内平台抓不到 | 反爬升级 | yt-dlp -U + cookies；最后兜底手工下 |
