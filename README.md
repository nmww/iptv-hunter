# iptv-hunter · 自主发现 IPTV 直播源整合引擎

[![Downloads](https://img.shields.io/github/downloads/nmww/iptv-hunter/total?style=flat-square&label=downloads)](https://github.com/nmww/iptv-hunter/releases)
[![Release](https://img.shields.io/github/v/release/nmww/iptv-hunter?style=flat-square&label=release)](https://github.com/nmww/iptv-hunter/releases/latest)
[![Stars](https://img.shields.io/github/stars/nmww/iptv-hunter?style=flat-square)](https://github.com/nmww/iptv-hunter/stargazers)
[![Daily Update](https://img.shields.io/github/actions/workflow/status/nmww/iptv-hunter/daily.yml?style=flat-square&label=daily%20update)](https://github.com/nmww/iptv-hunter/actions/workflows/daily.yml)
[![Last Commit](https://img.shields.io/github/last-commit/nmww/iptv-hunter?style=flat-square&label=updated)](https://github.com/nmww/iptv-hunter/commits/main)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-daily-2088FF?style=flat-square&logo=githubactions&logoColor=white)
![ffmpeg](https://img.shields.io/badge/validator-ffprobe%20%2F%20ffmpeg-3FA34D?style=flat-square)
![M3U8](https://img.shields.io/badge/output-M3U%2FM3U8-000000?style=flat-square)

一个**不预置任何固定源清单**、完全靠运行时网络发现来采集、验证、整合 IPTV 直播源的引擎，
**并内置一组高信任直链种子**作为播放可用性的骨架。每天定时自动搜索全网新出现的源，验证通过即接入、
失效即淘汰，最终在 **GitHub** 上产出可被 VLC / TiviMate / APTV / DIYP 直接订阅的 `iptv.m3u` 直链
（GitHub Release CDN 为主，raw 加速 / jsDelivr 备用）。

> ⚠️ 合规提示：本工具仅聚合**公开发布**的播放列表链接（来自 GitHub 公开仓库 / awesome 元列表 / 高信任种子），
> 自身不托管任何流媒体内容。可用性由代码中的 HTTP + `ffprobe` 验证链（可选 `ffmpeg` 真播放） + 维护者信誉为保障，
> 而非人工“记忆”。请遵守你所在国家/地区的法律法规，勿将产出用于商业分发。

---

## 一、最终订阅地址（播放器直接填这个）

> ⚠️ 国内宽带实测（2026-10-18）：`github.com` 直连下载、`raw.githubusercontent.com`、
> `cdn.jsdelivr.net` 默认域名经常**整体连不上或缓存卡死旧版**。以下按实测可达性排序。

| 用途 | 地址 | 说明 |
|------|------|------|
| 国内主用（raw 加速） | `https://gh-proxy.com/https://raw.githubusercontent.com/nmww/iptv-hunter/main/output/iptv.m3u` | 随 `main` 每日更新 |
| 备用 A（jsDelivr gcore） | `https://gcore.jsdelivr.net/gh/nmww/iptv-hunter@main/output/iptv.m3u` | 可能有缓存滞后 |
| 备用 B（ghproxy.net） | `https://ghproxy.net/https://raw.githubusercontent.com/nmww/iptv-hunter/main/output/iptv.m3u` | 另一个 raw 加速代理 |
| 备用 C（GitHub Release 直链） | `https://github.com/nmww/iptv-hunter/releases/latest/download/iptv.m3u` | 官方 CDN，国内网络可能连不上 github.com |

- **VLC**：`媒体 → 打开网络串流` 粘贴上面地址；或在 VLC 里 `视图 → 播放列表 → 右键“互联网”→ 添加为播客`。
- **TiviMate / APTV / DIYP**：在“添加播放列表”处选“URL”，粘贴上面地址即可。
- 仓库每日更新后，播放器拉取同一 URL 自动获得最新内容（无需改地址）。
- 纯文本版：把上面地址里的 `iptv.m3u` 换成 `iptv.txt` 即可。
- **不要用** `cdn.jsdelivr.net/gh/...@main/...`（国内节点缓存经常卡在旧版，purge 也刷不动）。

> 注：只有**流水线完整成功**时才会重新生成并回写 `output/iptv.m3u`、`output/iptv.txt` 并发布 `latest` 发行版；
> 运行失败不会用旧文件重发（工作流里 `Publish release` 已改为 `if: success()`）。
> 若看到「本批次无有效源」，通常是运行尚未结束或当天发现层为空，稍后刷新即可。

---

## 二、项目结构

```
iptv-hunter/
├── sources/
│   ├── seeds.json           # 冷启动种子（仅 awesome-iptv 类元列表仓库）
│   ├── curated.json         # 【骨架】高信任直链种子（同样需逐条验证通过才收录）
│   ├── registry.json        # 动态源注册表（发现引擎自动维护）
│   ├── graveyard.json       # 淘汰源墓地（30 天后自动回访复检）
│   └── local/               # 本地静态补充 m3u（可选，手动放入，不入库）
├── scripts/
│   ├── common.py            # 共享工具（HTTP/日志/归一化/配置）
│   ├── discover_sources.py  # 【核心】发现层：全网搜索新源（4 渠道）
│   ├── retire_sources.py    # 淘汰与回访（registry ↔ graveyard）
│   ├── fetch_sources.py     # 抓取层：下载 m3u 并解析频道（含 curated + registry + local）
│   ├── deduplicate.py       # 去重引擎（URL + 频道名双重归一化）
│   ├── validate_streams.py  # 流级验证（HTTP → ffprobe，可选 ffmpeg 第三层；候选收敛）
│   ├── generate_m3u.py      # M3U 生成（分组/EPG/台标/时间戳/每频道保最快 N 条）
│   └── run_all.sh           # 一键跑完整流水线（不含 git 推送）
├── output/
│   ├── iptv.m3u             # 最终输出（自动生成，已入库）
│   ├── iptv.txt             # 文本格式
│   └── log/                 # 验证/更新日志
├── .github/workflows/daily.yml       # GitHub Actions 每日自动运行（免费，单一平台）
├── config.ini               # 全局配置（并发/阈值/淘汰规则）
└── requirements.txt
```

---

## 三、registry.json 字段说明

每条记录代表一个被发现的播放列表源：

| 字段 | 含义 |
|------|------|
| `source_repo` | 来源 GitHub 仓库 `owner/name` |
| `playlist_url` | 播放列表 raw 直链 |
| `discovered_via` | 发现渠道：`github_search` / `recursive` / `awesome` / `search_engine` |
| `discovered_at` | 发现时间（ISO 8601 带时区） |
| `stars` | 仓库 star 数（发现时快照） |
| `last_push` | 仓库最近 push 时间 |
| `last_verified` | 最近一次验证通过时间；`null` 表示从未通过 |
| `last_attempt` | 最近一次实际验证尝试时间（用于 failed 源的重验节奏） |
| `consecutive_failures` | 连续验证失败次数，达到阈值即淘汰 |
| `status` | `discovered` / `verified` / `failed` / `retired` |

---

## 四、候选收敛与验证规则

### 1. 验证流程（`validate_streams.py`）

| 层 | 内容 | 默认 |
|----|------|------|
| 第一层 | `curl -I` 探测，200/302 视为可达（超时 `layer1_timeout = 5s`） | ✅ |
| 第二层 | `ffprobe` 必须返回视频编码信息（排除 HTML 错误页/伪流） | ✅ |
| 第三层 | `ffmpeg` 真实拉流 5s（`verify_seconds = 5`） | ❌ 仅 `require_layer3 = true` 时执行 |

- 验证并发默认 `workers = 64`（2026-12-31 由 20 提高，单轮验证约 84 分钟 → 优化后更快）。
- **第三层默认不执行**：旧代码在 `require_layer3 = false` 时仍会照跑 ffmpeg 再丢弃结果，
  这是早期每次运行超 2 小时被取消的根因之一；现已改为只在需要时执行。
- **候选收敛**（验证前）：
  - `failed` 源在 `failed_source_retry_days = 3` 天内跳过重验（到期自动重验，避免每天白验死源）；
  - 每频道（归一化名）最多验证 `max_candidates_per_channel = 8` 条候选，高信任源优先
    ——生成阶段每频道只保留前 3 条（`same_channel_keep`），多验无意义；
  - registry 的失败计数只统计**本轮真正验证过**的条目，被跳过的不会误记失败。
- 只有第一、二层通过（第三层开启时需三层都通过）的流才会进入生成阶段。

### 2. 生成规则（`generate_m3u.py`）

- 仅收录「验证通过」的流；若本次完全没有验证数据则降级为全部收录（防止列表被清空）。
- 每频道按 **高信任源优先 → 同档按响应时间升序** 保留前 N 条（`dedup.same_channel_keep = 3`）。
- 输出带 EPG、台标、分组与更新时间戳的 `iptv.m3u`，以及纯文本 `iptv.txt`。

---

## 五、淘汰与回访规则

- **淘汰**：registry 中某源连续验证失败次数 ≥ `retire.consecutive_failures_threshold`（默认 **3**，2026-12-31 由 7 调低）
  → 移入 `graveyard.json`，记录 `retire_reason`，避免误杀“暂时失效但会复活”的源（换域名/迁移）。
- **failed 源重验节奏**：连续失败后每 3 天（`validate.failed_source_retry_days`）重新验证一次，
  连续失败到阈值即淘汰；之前每天重复验证所有死源是浪费。
- **回访**：`graveyard.json` 中的源每 `retire.graveyard_revisit_days`（默认 30）天自动复活重准入，
  由下一轮验证决定去留。
- **仓库陈旧**：`last_push` 超过 `retire.repo_stale_days`（默认 90）天的仓库，发现层准入直接拒绝。

---

## 六、如何手动添加种子 / 静态源

1. **加高信任直链种子（骨架来源）**：编辑 `sources/curated.json`，追加一项
   `{"name": "...", "url": "https://.../x.m3u", "trust": "high"}`。
   这类源由维护者持续更新、可用性通常较高，但**同样要过逐条验证**才会被收录
   （不再免验证——死链/被地理封锁的也会被过滤掉）。**优先用这种方式扩充资源。**
2. **加发现入口（元列表）**：编辑 `sources/seeds.json`，追加 `type:"meta"` 的 awesome 类仓库。
   注意：种子只允许 awesome 元列表，**不要**把具体 IPTV 源地址写进 seeds.json。
3. **加固定本地源**：把任意 `.m3u` 文件放进 `sources/local/`，`fetch_sources.py` 会自动合入
   （这些文件被 `.gitignore` 忽略，不会上传到仓库）。

---

## 七、本地运行

```bash
pip install -r requirements.txt          # 需要 ffmpeg/ffprobe 已安装并在 PATH
bash scripts/run_all.sh                  # 跑全量流水线（不含 git 推送，产物在 output/）
bash scripts/run_all.sh --max 300        # 验证阶段最多 300 条（调试省时）
DRY=1 bash scripts/run_all.sh            # 各阶段 dry-run，不写文件/不推送
```

单独调试某个模块：`python scripts/discover_sources.py --dry-run` 等。

### 本地网络自检（个人自用最准，强烈推荐）

GitHub Actions 的验证服务器在**境外**，它验证通过 ≠ 你国内宽带能播（地理封锁/限速）。
要拿到「你这边真能放」的列表，用本机跑自检脚本（用你家网络逐条探测）：

```bash
# 本机先装 ffmpeg（含 ffprobe）：Mac `brew install ffmpeg`；Linux `apt install ffmpeg`
python3 scripts/clean_local.py                 # 读已发布订阅，输出 output/iptv-clean.m3u
python3 scripts/clean_local.py --group 央视,卫视   # 只保留指定分组
python3 scripts/clean_local.py --workers 24 --timeout 8
```

脚本只保留「ffprobe 能取到编码」的源（VLC 同样放不了拿不到编码的流），按响应速度排序，
输出 `output/iptv-clean.m3u`，VLC 直接打开即可。这是剔除「国内连不上」源最准的办法。

---

## 八、部署（每日自动更新，免费，GitHub 单一平台）

> 本项目**仅托管在 GitHub 公开仓库**（国内 Gitee 对 IPTV 聚合类内容有合规风险，已主动撤离）。
> 产物通过 **GitHub Actions** 回写本仓库 `main` 分支，并发布到 `latest` 发行版。

### GitHub Actions 自动定时（免费，已配好）
1. 工程已位于 `nmww/iptv-hunter`（公开仓库）。
2. 无需任何密钥：`GITHUB_TOKEN` 由 GitHub 自动注入（发现层搜索配额即用）。
3. 工作流在 `.github/workflows/daily.yml`，**每天北京时间 00:00（= UTC 16:00）** 自动跑，
   作业超时 `timeout-minutes: 180`（早期 120 分钟会被全量验证拖超时）。
4. 每次成功运行会：① 提交更新后的 `output/iptv.m3u`、`output/iptv.txt` 与 registry 到 `main`；
   ② 发布/更新 `latest` 发行版（失败时不再重发旧文件）；③ `purge` jsDelivr 备用缓存。
5. Actions 标签页 → 点 **“Run workflow”** 可手动立即触发一次。

### 本地 / 云服务器定时任务（等价效果，无需 GitHub Actions）
```bash
# 每天北京 02:00 执行（crontab -e）；产物自行 git 提交回仓库即可
0 2 * * * cd /path/to/iptv-hunter && GITHUB_TOKEN=yyy bash scripts/run_all.sh >> output/log/cron.log 2>&1 && \
  cd /path/to/iptv-hunter && git add output/ && git commit -m "update" && git push origin main
```

---

## 九、常见故障排查表

| 现象 | 可能原因 | 处理 |
|------|----------|------|
| `iptv.m3u` 只有头部注释「本批次无有效源」 | 运行尚未结束 / 当天发现层 0 入库 / 验证全挂 | 手动触发一次流水线，看 Actions 日志的「新增源条目」数 |
| 订阅地址拉到的是旧内容 | jsDelivr `@main` 浮动缓存滞后（国内节点尤甚） | 换用 Release 直链 `releases/latest/download/iptv.m3u` 或 raw 加速地址；或临时用 raw 直链 |
| Action 运行失败、状态 `cancelled` | 任务超过 `timeout-minutes` 被取消 | 优先降低候选量：`max_candidates_per_channel`、`failed_source_retry_days`；必要时调大超时 |
| 发现层新增 = 0 | 查询词被二次编码 / 准入 stars 门槛过狠 | 已修复：查询改原始字符 + 准入不再卡 stars；必要时 `discover --dry-run` 观察 |
| `ffprobe/ffmpeg` 报错 | 本机未装或不在 PATH | `brew install ffmpeg`（Mac）/ `apt install ffmpeg`（Linux） |
| 验证极慢 / CI 超时 | 流条数过多 / 并发太低 | 调 `validate.workers`；或设 `validate.max_streams` 小值（如 200）做调试 |
| 大量源很快被淘汰 | 源本身失效 / 网络出口被地理封锁 | 属正常；引擎会自动替换，可放宽 `consecutive_failures_threshold` |

---

## 十、三条自查命令（阶段 4）

```bash
# ① 发现层每天是否真的搜到新仓库（观察输出，不触动验证/推送）
python scripts/discover_sources.py --dry-run

# ② registry.json 规模与状态分布是否随时间稳步增长
python3 -c "import json;r=json.load(open('sources/registry.json'));from collections import Counter;print(Counter(x['status'] for x in r));print('总数',len(r))"

# ③ graveyard.json 中的源是否在 30 天后被回访复检复活
python3 -c "import json;g=json.load(open('sources/graveyard.json'));print('墓地',len(g));[print(x['source_repo'],x.get('last_revisit')) for x in g[:10]]"
```

---

## 十一、设计红线（已落实到代码）

1. **发现层禁止白名单**：除 `seeds.json` 的 awesome 元列表外，发现引擎不硬编码任何具体源地址。
2. **高信任种子是显式例外**：`sources/curated.json` 收录的维护良好公开 m3u（iptv-org / fanmingming 等）
   作为播放可用性的骨架；但**同样逐条验证**后才收录（死链/被地理封锁的也会被过滤掉）。
3. **代码即猎手**：发现由 Python（GitHub Search API + HTML 解析）完成，而非人工列举。
4. **质量硬门槛**：registry 中的发现源必须过仓库级准入 + 逐条流级验证才入库。
5. **动态注册表**：registry / graveyard 的增删由程序自动完成，禁止人工维护。
