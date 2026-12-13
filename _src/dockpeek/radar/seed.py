"""Seed data: the MePro asset ledger + the five forked projects.

Content here is code-managed and overwritten on every boot; only baseline/ignore live
in the DB as user state. Ports follow `Readme/docker部署容器端口规范.md`.
"""
from __future__ import annotations

from typing import Any

SEED: list[dict[str, Any]] = [
    # ---------------- 基础服务 ----------------
    {
        "key": "dockpeek", "title": "Dockpeek", "category": "basic",
        "port_doc": "61001", "function": "容器总览与一键更新（本页即二开版）",
        "repo": "dockpeek/dockpeek", "repo_kind": "fork",
        "compose_path": "/vol1/1000/SYS/Docker/Dockpeek/docker-compose.yml",
        "containers": ["dockpeek"],
        "enabled": 1,
        "image": "dockpeek-radar:1.3.0", "tag_prefix": "v", "strategy": "release",
        "baseline_ref": "v1.7.3",
        # the running image carries the upstream version as $VERSION ("1.7.3-radar.6");
        # keep the -radar suffix so the page shows which patch level is deployed
        "probe": {"type": "exec", "container": "dockpeek",
                  "cmd": ["sh", "-c", "echo $VERSION"],
                  "pattern": "^(\\d+\\.\\d+\\.\\d+[-\\w.]*)", "prefix": "v"},
        "touched_files": [
            "dockpeek/radar/：上游版本蓝图（store / github / probe / checker / seed）",
            "templates/index.html + _radar.html：Upstream / Inventory 两个视图",
            "js/modules/radar.js + css/radar.css：前端",
            "docker-compose.yml：data 卷、源码与 SYS/Docker 只读挂载",
        ],
        "risk": "shell", "risk_label": "薄壳",
        "risk_note": "以蓝图与视图挂载为主，不改 dockpeek 原函数体；跟版时按 RADAR-FORK 标记定位冲突。",
        "steps": ["git fetch upstream && git rebase upstream/main", "只解 RADAR-FORK 块冲突", "重建镜像，验三视图 + 更新/日志/prune"],
        "baseline_note": "dockpeek v1.7.3 (d506f3a) 为基线",
    },
    {
        "key": "hindsight", "title": "Hindsight", "category": "basic",
        "port_doc": "61004 · 61005", "function": "Agent 长期记忆库（PG + ParadeDB 检索）",
        "repo": "vectorize-io/hindsight", "repo_kind": "upstream",
        "containers": ["hindsight-app", "hindsight-db"], "enabled": 0,
    },
    {
        "key": "qinglong", "title": "青龙", "category": "basic",
        "port_doc": "61050", "function": "定时任务面板（Python / JS / Shell）",
        "repo": "whyour/qinglong", "repo_kind": "upstream",
        "containers": ["qinglong"], "enabled": 0,
    },
    {
        "key": "nexttodo", "title": "NextTodo", "category": "basic",
        "port_doc": "61060", "function": "极简待办（局域网 http 二开）",
        "repo": "JunieXD/NextTodo", "repo_kind": "fork",
        "containers": ["nexttodo"], "enabled": 1,
        "image": "nexttodo:lan", "tag_prefix": "v", "strategy": "release",
        "baseline_ref": "v0.1.625",
        "baseline_note": "真改源码，剩 6 处前端定制 + 1 个环境变量；auth/llm/内网限制三处旧补丁已被上游吸收",
        "probe": {"type": "file", "path": "nexttodo/src/CHANGELOG.md",
                  "pattern": "^##\\s+(\\d+\\.\\d+\\.\\d+)", "prefix": "v"},
        "touched_files": [
            "apps/web/vite.config.ts：git 调用 try/catch，无 .git 构建不崩（commit 兜底 0000000）",
            "apps/web/src/main.tsx：SW 仅在 !native && isSecureContext 时注册（http 下不注册也不报错）",
            "apps/web/src/theme.ts：新增 Font / font() / setFont() / useFont()，root.dataset.font",
            "apps/web/index.html：首帧脚本写 data-font，避免刷新闪回默认字体",
            "apps/web/src/styles/base.css：:root[data-font=…] 四套字体栈 + .font-sample",
            "apps/web/src/views/AppearanceSettings.tsx：「字体」段（Select + 样例行）",
            "compose.yaml：NEXTTODO_AI_PRIVATE_NETWORK=\"true\"（必须字面 true，写 1 会 clap 报错）",
        ],
        "risk": "source", "risk_label": "源码",
        "risk_note": ("只剩部署适配类改动，没有业务逻辑补丁。旧的三处（auth.rs 密码 6 位、llm.rs 放开 http、"
                      "Https.public_only）已被上游原生吸收：密码现在 1–128、check_url 接受 http、内网模型有 "
                      "--ai-private-network 开关 —— 不要再打这三个补丁。剩余改动集中在 theme / index.html / "
                      "base.css / AppearanceSettings，上游一重排外观页或重写主题模块就要重放。"),
        "steps": [
            "`git -C NextTodo-work fetch --tags`，在 lan 分支 `git merge v0.1.xxx`，冲突优先取上游",
            "重点看 theme.ts 与 AppearanceSettings.tsx 结构是否变",
            "字体四档若上游已支持就整段删掉，减少改动面",
            "`docker build -f deploy/Dockerfile.lan -t nexttodo:lan src`，然后必须 `up -d --force-recreate`",
            "验：外观页字体四档 + 刷新保留；内网 LLM /ai/models 能返回模型",
        ],
    },
    {
        "key": "pcaccessories", "title": "PC 配件台账", "category": "basic",
        "port_doc": "61090", "function": "多机配件流转与库存记录",
        "repo": "", "repo_kind": "self",
        "containers": ["PCAccessoriesList"], "enabled": 0,
    },

    # ---------------- 视频音频 ----------------
    {
        "key": "wbdown", "title": "wbdown", "category": "media",
        "port_doc": "61101", "function": "微博博主原创内容备份下载",
        "repo": "otones/wbdown", "repo_kind": "self",
        "containers": ["wbdown"], "enabled": 0,
    },
    {
        "key": "ani-rss", "title": "ani-rss", "category": "media",
        "port_doc": "61102 · 61103", "function": "追番自动下载 + 专用 qBittorrent",
        "repo": "wushuo894/ani-rss", "repo_kind": "upstream",
        "containers": ["ani-rss", "ani-rss-qb"], "enabled": 0,
    },
    {
        "key": "tr-1", "title": "Transmission #1", "category": "media",
        "port_doc": "61104 · 51414", "function": "BT 下载器（刷魔力值）",
        "repo": "chisbread/transmission", "repo_kind": "upstream",
        "containers": ["Tr-1"], "enabled": 0,
    },
    {
        "key": "tr-2", "title": "Transmission #2", "category": "media",
        "port_doc": "61105 · 51415", "function": "BT 下载器（第二个实例）",
        "repo": "chisbread/transmission", "repo_kind": "upstream",
        "containers": ["Tr-2"], "enabled": 0,
        "note": "61104 / 61105 两个端口尚未写进端口规范",
    },
    {
        "key": "rust-srec", "title": "rust-srec", "category": "media",
        "port_doc": "61111 · 12555", "function": "抖音直播录制 + 后处理流水线（二开）",
        "repo": "hua0512/rust-srec", "repo_kind": "fork",
        "containers": ["rust-srec", "rust-srec-frontend"], "enabled": 1,
        "image": "ghcr.io/hua0512/rust-srec:v0.9.0", "tag_prefix": "rust-srec-v", "strategy": "release",
        "baseline_ref": "rust-srec-v0.9.0",
        "baseline_note": "官方镜像；二开全在 config/ 挂载内（4 个 shim + 预设 4 步），镜像层已归零",
        "probe": {"type": "image_tag", "pattern": ":(v\\d[\\w.\\-]*)$", "prefix": "rust-srec-"},
        "touched_files": [
            "config/bin/compress-shim：FFMPEG_PATH 全局包装，只对含 -i 且 -c:v libx265|libx264|*_vaapi|*_qsv|*_nvenc 的调用注入 -maxrate/-bufsize（源码率 95% 封顶）",
            "config/bin/danmaku-shim：按真实分辨率传 -r WxH；空 XML（无 <d>）写合法空 ASS 后跳过",
            "config/bin/asr-shim：抽音轨调 SenseVoice，把语音字幕并入弹幕 ASS（style ASR）",
            "config/bin/baidupcs-shim：upload 时把含 emoji 的文件名复制改名再传，其它子命令透传",
            "预设「抖音标准处理」4 步：compress_hevc_max → danmu_to_ass → asr → baidupcs_upload",
            "platform-douyin：double_screen、ttwid 全局共享、skip_interactive_games、paired_segment_pipeline",
            "compose：devices /dev/dri、cpuset 0-7、mem 4G、FFMPEG_PATH=/app/config/bin/compress-shim",
        ],
        "risk": "mount", "risk_label": "挂载层",
        "risk_note": ("4 个 shim 全部硬编码容器内绝对路径（/usr/local/bin 下的 ffmpeg、ffprobe、DanmakuFactory、"
                      "BaiduPCS-Go）。上游换基础镜像、挪内置二进制位置或改 processor 的 config schema，shim 会静默失效"
                      "（透传或找不到文件），表现为码率不封顶、字幕不合并、上传失败而不是报错。danmaku-shim 走的是已被"
                      "标记弃用的 external binary 方式，上游移除后必须切到原生字段。"),
        "steps": [
            "换 tag 后先验 shim 目标还在：`docker exec rust-srec ls -l /usr/local/bin/ffmpeg /usr/local/bin/ffprobe /usr/local/bin/DanmakuFactory /usr/local/bin/BaiduPCS-Go`",
            "确认 remux 仍读 FFMPEG_PATH（v0.9.0 已移除 binary_path，预设 compress 步里那个字段现在是死配置）",
            "跑一条真实录制走完 4 步，确认 compress / danmu / asr / upload 全 COMPLETED",
            "验码率封顶：输出 ≈ 源 95%，且 ASS 里同时有弹幕与 ASR 两段",
            "若上游移除 external binary：把 danmaku 切到原生 width/height/display_area/scroll_area 字段",
        ],
    },
    {
        "key": "quickcut", "title": "QuickCut", "category": "media",
        "port_doc": "61130", "function": "浏览器内无损剪辑（LosslessCut 薄壳）",
        "repo": "mifi/lossless-cut", "repo_kind": "fork",
        "containers": ["quickcut"], "enabled": 1,
        "image": "quickcut:dev", "tag_prefix": "v3.", "strategy": "release",
        "baseline_ref": "v3.70.2",
        "baseline_note": "薄壳，只消费 AppImage 与 --http-api，不改上游源码；版本靠人工记（asar 里读不到）",
        "probe": {"type": "image_tag", "pattern": ":(v3\\.[\\w.]+)", "prefix": ""},
        "touched_files": [
            "backend/{main,jobs,lc,core}.py：FastAPI 封装，文件浏览 / 探针 / 时间轴打点 / 调 http-api 导出 / 任务队列",
            "web/{index.html,app.js,style.css}：自研前端（浏览器内无损剪辑界面）",
            "Dockerfile：FROM losslesscut:web，装 python3，复用容器内 Electron 运行时与 bundled ffmpeg",
            "entrypoint.sh：Xvfb 影子显示 + `losslesscut --http-api 8080` + uvicorn :8000",
            "compose：/vol1/1000 挂载、shm 1g、cache 20G 上限、QUICKCUT_ROOTS=/data/录播",
        ],
        "risk": "shell", "risk_label": "薄壳",
        "risk_note": ("不改上游源码，只吃 AppImage 与 `--http-api`。上游改 HTTP API 路径/字段、或换 Electron 启动参数，"
                      "切点导出会直接坏；这类破坏性变更通常不写在小版本号里。基础镜像 losslesscut:web 是我们自己构建的，"
                      "换 AppImage 必须连带重建它。"),
        "steps": [
            "换 AppImage 后先 `curl http://127.0.0.1:8080/` 确认 http-api 起来",
            "在 UI 里做一次真实切割导出，确认返回 JSON 字段没变",
            "确认 `--settings-json` 的 exportConfirmEnabled / enableSmartCut 仍被识别",
        ],
    },
    {
        "key": "voicestudio", "title": "VoiceStudio", "category": "media",
        "port_doc": "61190", "function": "本地语音克隆 / TTS / 视频配音",
        "repo": "debpalash/VoiceStudio", "repo_kind": "upstream",
        "containers": ["voicestudio"], "enabled": 0,
    },
    {
        "key": "sensevoice", "title": "SenseVoice", "category": "media",
        "port_doc": "61191", "function": "语音转写 HTTP 封装（FunASR）",
        "repo": "modelscope/FunASR", "repo_kind": "fork",
        "containers": ["sensevoice"], "enabled": 0,
        "image": "sensevoice:local", "tag_prefix": "v1.4.", "strategy": "release",
        "baseline_ref": "v1.4.24",
        "baseline_note": "自建 HTTP 封装；Dockerfile 未钉 funasr 版本。容器 2026-12-11 已卸载，需要时再起",
        "probe": {"type": "exec", "container": "sensevoice",
                  "cmd": ["python", "-c", "import funasr;print(funasr.__version__)"],
                  "pattern": "(\\d+\\.\\d+\\.\\d+)", "prefix": "v"},
        "touched_files": [
            "app.py：自建 HTTP 封装（/health、上传音频 → SenseVoice-Small 转写、输出纯文本与 ASS）",
            "Dockerfile：python:3.11-slim + CPU 版 torch/torchaudio + `pip install funasr`（没钉版本）",
            "compose：端口 61191、/models 挂载、OMP_NUM_THREADS=4、mem 8G、/health 探针",
            "models/：SenseVoice-Small + VAD 权重（MODELSCOPE_CACHE）",
        ],
        "risk": "wrapper", "risk_label": "封装",
        "risk_note": ("Dockerfile 里 `pip install funasr` 没钉版本 —— 每次重建镜像都会漂到当时的最新版，落后数因此不可复现"
                      "（现在跑的 1.4.24 就是这么来的）。FunASR 的 release 只有 PyPI 校验信息、没有变更说明，只能看 commit；"
                      "我们只用 funasr 这个包，接口层跨小版本通常稳定，但推理参数偶有调整。"),
        "steps": [
            "先把 Dockerfile 里的 funasr 钉成当前版本（1.4.24），保证以后重建不漂",
            "再按需升到目标版本，用同一段音频跑一遍，对比输出文本",
            "文本一致再换生产容器；不一致回退并记录差异",
            "模型不用换（SenseVoice-Small 未变）",
        ],
    },
    {
        "key": "frame-pick", "title": "帧选 Frame Pick", "category": "media",
        "port_doc": "61192", "function": "视频抽帧挑封面（人脸 + 画质打分）",
        "repo": "otones/frame-pick", "repo_kind": "fork",
        "containers": ["frame-pick"], "enabled": 0,
        "image": "frame-pick:3.8.1", "tag_prefix": "v", "strategy": "release",
        "baseline_ref": "v3.8.1",
        "baseline_note": "compose project 名是 src、容器名 frame-pick；仓库无 release/tag，版本只能靠镜像 tag 手记，暂不追踪上游",
        "probe": {"type": "image_tag", "pattern": ":([\\w.]+)$", "prefix": "v"},
        "touched_files": [
            "src/：抽帧 + 人脸检测 + 画质打分（清晰度 / 曝光 / 构图）",
            "Dockerfile：自带 ffmpeg 与 opencv，镜像 tag 跟版本号",
        ],
        "risk": "source", "risk_label": "源码",
        "risk_note": "改动集中在打分逻辑；上游换推理库或改输出 JSON 结构时，前端取图逻辑要跟着调。",
        "steps": [
            "在 src 目录 `git fetch upstream && merge`",
            "重建镜像后必须 `up -d --force-recreate`（compose project 名是 src，别在别的目录 compose）",
            "拿一条真实视频跑完整流程，验抽帧数量与打分排序",
        ],
    },

    # ---------------- 财务 ----------------
    {
        "key": "postsaver", "title": "PostSaver", "category": "finance",
        "port_doc": "61211", "function": "NGA / S1 帖子存档（Markdown + 图片）",
        "repo": "", "repo_kind": "self",
        "containers": ["postsaver"], "enabled": 0,
    },
    {
        "key": "ai-goofish-monitor", "title": "闲鱼监控", "category": "finance",
        "port_doc": "61212", "function": "闲鱼商品监控 + AI 估价",
        "repo": "Usagi-org/ai-goofish-monitor", "repo_kind": "upstream",
        "containers": ["ai-goofish-monitor-app"], "enabled": 0,
    },

    # ---------------- 偶活 ----------------
    {
        "key": "idol-calendar", "title": "偶活日历", "category": "idol",
        "port_doc": "61301", "function": "偶像团体 / 演出 / 出席人员记录",
        "repo": "", "repo_kind": "self",
        "containers": ["idol-calendar"], "enabled": 0,
    },

    # ---------------- 资讯 ----------------
    {
        "key": "freebie-radar", "title": "freebie-radar", "category": "news",
        "port_doc": "61401", "function": "资源雷达：采集 → 规则初筛 → AI 定级",
        "repo": "ZiChuanLan/freebie-radar", "repo_kind": "upstream",
        "containers": ["freebie-radar-radar-1"], "enabled": 0,
    },
    {
        "key": "karakeep", "title": "Karakeep", "category": "news",
        "port_doc": "61402", "function": "自建收藏夹 / 稍后读（无头 Chrome + 全文检索）",
        "repo": "karakeep-app/karakeep", "repo_kind": "upstream",
        "containers": ["karakeep-web-1", "karakeep-chrome-1", "karakeep-meilisearch-1"], "enabled": 0,
    },
]

CATEGORIES = [
    ("basic", "基础服务", "61001-61099"),
    ("media", "视频音频下载处理", "61101-61199"),
    ("finance", "财务金融投资", "61201-61299"),
    ("idol", "偶活", "61301-61399"),
    ("news", "资讯聚合与内容雷达", "61401-61499"),
    ("other", "未纳入号段", ""),
]

CATEGORY_SHORT = {"basic": "基础", "media": "视音频", "finance": "金融",
                  "idol": "偶活", "news": "资讯", "other": "其他"}

KIND_LABEL = {"upstream": "上游", "fork": "二开", "self": "自建", "unknown": "未登记"}


def loader():
    return SEED
