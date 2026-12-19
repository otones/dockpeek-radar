# dockpeek-radar DEVLOG

## 2026-12-13 — v1.0.0：dockpeek 二开落地，替换 61001

基线：dockpeek v1.7.3（commit `d506f3a`，MIT），源码 `_src/`，镜像 `dockpeek-radar:1.0.0`
（`VERSION=1.7.3-radar.1`）。

### 后端（新增 `dockpeek/radar/`）
- `store.py`：SQLite `/data/radar.db`，project / release_cache / check_run / upstream_item。
  内容字段每次启动按 seed 覆盖；`baseline_ref/at`、`ignore_ref` 只在首次为空时写入，之后永不覆盖。
  修掉一个初版 bug：首次 INSERT 漏了 `baseline_ref/at`，导致 3 个项目永远「未检查」。
- `github.py`：releases 优先、tags 兜底，`tag_prefix` 过滤，排除 draft/prerelease，ETag 条件请求走
  `release_cache`；403 限额、404、超时都给中文原因。
- `probe.py`：`file` / `exec` / `image_tag` 三种本地版本探针 + 部署漂移（容器 ImageID vs 同名 tag）。
- `checker.py`：落后 = release 列表里基线之上条数；本地版本比基线新 → 基线自动前移；
  `flock` 保证 2 个 gevent worker 只有一个跑调度，6h 一轮、启动 30s 后首轮。
- `inventory.py`：docker.sock 实时台账，compose project 为合并键，`src → frame-pick` 别名；
  端口只在「落在 61001-61499 却没写进规范」时告警（BT 监听口 51414/51415 不再误报）。
- `__init__.py`：`/radar/api/projects|check|inventory|baseline|ignore`，登录保护复用 dockpeek 配置。

### 前端（改动都在 `RADAR-FORK` 标记内）
- 头部三视图 tab（Containers / Upstream / Inventory），hash 记忆，进入即懒加载。
- Upstream 表：Name / 分类 / Image / Upstream / Containers；红「落后 N」徽标 + 部署漂移提示。
- 详情 modal 复用 dockpeek `.modal-overlay/.modal-content`：01 版本时间线 / 02 改动文件 / 03 合并步骤 / 04 风险；
  底部 复制步骤 · 忽略此版本 · 打开上游 · 前移基线。
- 搜索语法：`#分类`、`behind:>0`、`upstream:owner/repo`。
- 窄屏：只加了头部换行 + tab 均分，表格沿用 dockpeek 的横向滚动；430px 下 0 横向溢出。

### 修掉的问题
1. 首次构建卡 14 分钟：直接 `docker pull python:3.11-slim` 走 daemon 里的 registry-mirror 秒过；
   构建内 pip 走 `PIP_INDEX_URL`（清华）6 秒装完 —— 原来卡在 pypi.org。
2. `containers` 字段是 JSON 文本，初版按逗号切 → 探针拿不到容器名（sensevoice/quickcut 全「未检查」）。
3. 容器名与 seed 不符：`Tr-1/Tr-2`、`PCAccessoriesList`、`ai-goofish-monitor-app`、`karakeep-*-1`、
   `freebie-radar-radar-1`、`rust-srec` 还有 `rust-srec-frontend` —— 全部按 `docker ps` 实测校正。
4. sensevoice 容器 2026-12-11 已卸载、frame-pick 仓库无 release/tag → 两者 `enabled=0`，不再刷「检查异常」。
5. 时间线「新」徽标原来对基线以下的老版本也亮，改成按基线在列表中的位置判定。
6. 窄屏 header（h1 + 3 tab + 控件）挤出 93px 横向滚动 → ≤760px 头部改纵向、tab 均分。

### 部署
- staging：`/vol1/1000/docker/dockpeek-radar`（build context `app/`，61006），QC 通过。
- 切换：`/vol1/1000/SYS/Docker/Dockpeek/docker-compose.yml` 改为 `image: dockpeek-radar:1.0.0`，
  挂 `data`（/vol1/1000/docker/dockpeek-radar/data）、`docker.sock:rw`、`/vol1/1000/docker:ro`、
  `/vol1/1000/SYS/Docker:ro`；`up -d --force-recreate`，61001 变为二开版。
- 下线：staging `dockpeek-radar` 容器、`repo-watch` 容器（61006 释放）。

### 验收（Edge + Playwright，1440 / 430）
- 61001：25 容器表正常；Upstream 3 项（nexttodo 落后 1、rust-srec 落后 1、quickcut 已最新）；
  Inventory 20 项目 25 容器 24 运行；搜索 61006 命中 1；modal 4 段、0 横向溢出。
- 0 pageerror / 0 console.error / 0 个 4xx；1440 与 430 均 0 文档横向滚动。
- 动作：baseline 前移后 behind 0，再回退 `v0.1.625` 恢复 behind 1；ignore 置位与清空均生效；未知项目 404。

### 跟版
`git fetch upstream && git rebase upstream/main`，冲突只可能在 4 个 `RADAR-FORK` 挂载点与
`templates/index.html`；`patches/` 存档 diff。

---

## 2026-12-13 10:05 — 界面全量中文化（1.0.2）

### 范围
dockpeek 原版英文界面 + 二开三视图统一中文，品牌名 `dockpeek`、`Traefik`、`GitHub`、`JSON`、
`Swarm`、`Compose` 保留原文。

### 改动
- 模板：`index.html`（tab、表头、列菜单、主题菜单、更新/清理弹窗、页脚、搜索 placeholder、tooltip）、
  `login.html`（标题、用户名、密码、登录按钮）、`_radar.html`（表头、检查按钮、搜索提示）
- JS：`modals.js`、`data-fetch.js`、`filters.js`、`prune.js`、`cell-renderer.js`、
  `status-renderer.js`、`constants.js`（退出码说明、时长单位）、`uptime.js`（不到 1 分钟）、
  `container-stats.js`、`logs-viewer.js`（控件、tail 选项、字号、状态栏）
- 后端：`main.py` 的 `error` 文案、`auth.py` 登录失败提示
- 状态列改为中文显示（运行中 / 健康 / 不健康 / 已暂停 / 已退出 / 已创建 / 已停止 / 无），
  class 判断与 tooltip 仍用原始 docker 状态值；`(up: 2 days)` → `（已运行 2 天）`

### 验收（Edge + Playwright，1440 / 430）
- 文本节点全量扫描：login / 容器 / 列菜单 / 日志 / 上游 / 详情 / 资产台账
  剩余英文全部是数据（容器名、镜像名、端口、文件路径、仓库名、日志原文）
- 0 pageerror、0 console.error、0 个 4xx；430 无横向滚动（scrollW = 430）
- 截图 `qc-test/zh-0*.png`

---

## 2026-12-13 11:10 — 设计 v1.1：台账并入容器表（未实施）

- 结论：删除 Inventory 视图。台账 6 列里 4 列是容器表已有信息（项目=名称/栈、端口、容器数、compose=栈），
  真正新增只有分类与功能；compose 路径恒为 `.../docker-compose.yml`，零信息，删列改为栈列 title + 详情一行
- 容器表新增两列（分类、功能），进列菜单可隐藏可拖拽；分类点选 = 写 `#分类` 搜索；规范告警改为分类格黄点
- 接口 `/radar/api/inventory` → `/radar/api/assets`（byContainer 索引 + orphans），60s 缓存不变
- 上游仍为独立视图（项目粒度、带合并步骤），容器详情加一行「上游」
- 详细方案见 `DESIGN.md` §10

---

## 2026-12-13 11:25 — v1.1 落地：台账并入容器表（1.1.1）

### 改动
- 删视图：`资产台账` tab、`#view-inventory`、`renderInventory/loadInventory`、`inventory.snapshot` 分类分组层
- 容器表加两列：`分类`（色点+短名）、`功能`（单行省略，title 全文），位于 `栈` 之后；
  进列菜单（可拖拽/可隐藏/持久化），`重置全部` 与 `DEFAULT_ORDER` 同步
- `GET /radar/api/assets`：`byContainer`（分类/功能/告警/compose 项目/路径）+ `orphans` + stats
- 分类点选 = 写 `#分类` 搜索，再点取消；青色告警点角标（title 三因）；`warn:1` 可筛
- 搜索扩展：`#分类` 匹配 categoryLabel/category，`warn:1` 匹配有规范告警的行；
  普通词也匹配功能与分类
- 顶部一行统计：`23 个容器 · 18 个项目 · 分类 23/23 · 1 项规范告警`（告警数可点）
- 列宽：名称 nowrap、栈 104px 省略、功能 200px 省略，避免加列后名称换行

### 验收（Edge + Playwright，1440 / 430）
- 23 行、分类/功能 0 空白；`#金融` 2 行、`#视音频` 10 行、`warn:1` 1 行（idol-calendar）
- 点分类 → `#金融`，再点 → 清空回到 23 行
- 旧 `columnOrder`（9 列）兼容：分类/功能自动插到 `栈` 后，不丢列
- 隐藏功能列 → 刷新后仍隐藏（23 格 + 1 表头）
- 0 pageerror / 0 console.error / 0 个 4xx；430px 整页无横向滚动（表内 1168px 横向滚动属 dockpeek 原行为）
- 截图 `qc-test/mg-01-containers.png`、`mg-02-catfilter.png`、`mg-03-mobile.png`、`mg-final-02-menu.png`

### 未做
- 容器详情弹窗的「上游」一行（§10.4）留到下一版；当前从容器页到上游仍走顶部 tab

---

## 2026-12-13 13:20 — v1.2 落地：分类排序 + 容器详情页（1.2.0）

### 改动
- `分类` 表头加 `sortable-header` / `data-sort-column="category"`；`filters.js` 排序分支按
  `categoryRank()`（seed 分类序：基础0 视音频1 金融2 偶活3 资讯4 其他5 未登记9）比较，不改 `/api/containers`
- 容器名后加 `ⓘ`（绝对定位，不撑行高）→ 新模块 `js/modules/container-detail.js`，
  复用 `#radar-modal`，四段：01 项目（仓库/上游版本/端口规范/同栈容器/告警）、
  02 挂载的文件夹（宿主→容器、目录/文件/卷、rw/ro、能否校验到）、03 端口与网络、04 运行
- 新接口 `GET /radar/api/containers/<name>`：`probe.container_facts()`（只读 daemon，env 只给项数）
  + `inventory.project_entry()`（同一份 seed/DB 语义）+ `host_exists/host_kind`
- 端口按 (容器端口, 宿主端口) 合并多绑定地址；compose 网络名同时是 networkMode 时只显示一次
- 样式：`.cd-*` 一组 + 窄屏挂载表转卡片式；`宽限 max-height 80vh→86vh`；
  详情按钮绝对定位 + 名称格 padding-right 26px，避免长名换行

### 验收（MePro 61001，1.2.0，Edge + Playwright 1440/430）
- 23 行；分类升序 基础×6 → 视音频 → 金融 → 偶活 → 资讯×4，名次单调，降序严格逆序
- `ai-goofish-monitor-app` 6 个挂载全在，`.env`=文件、目录=目录、`/var/run/docker.sock`=路径；
  `dockpeek` 4 个挂载，`/host/docker`、`/host/sysdocker` 识别为目录
- 端口 61212 两绑定地址合并为一条；compose 文件状态「在」；环境变量只显示「39 项（值不显示）」
- 深色主题可读；430 挂载表卡片化，`scrollWidth=430`；0 pageerror / 0 console.error / 0 4xx
- 截图 `qc-test/mg-final-01.png`、`det-01-sorted.png`、`det-05-top.png`、`det-06-bottom.png`、`det-07-dark.png`、`det-08-mobile.png`

### 部署
- staging（61006）建 → 验 → `docker compose down` 已删，当前只有 61001 一个实例
- prod `/vol1/1000/SYS/Docker/Dockpeek/docker-compose.yml` image → `dockpeek-radar:1.2.0`，
  `up -d --force-recreate`；`docker inspect` 确认 Image=`dockpeek-radar:1.2.0`

---

## 2026-12-14 00:20 — 发布到 GitHub（otones/dockpeek-radar，public）

- 首个 commit 90 文件、19982 行；仓库根 = 项目根，`_src/` 保留完整上游源码树（构建入口 `_src/Dockerfile`）
- 新增根 `README.md`（对外门面：加了什么 / 目录 / 运行 / 许可，并列出新增与改动文件范围）
- 新增 `docker-compose.yml`：`build: ./_src`（VERSION 1.7.3-radar.5）→ `dockpeek-radar:1.2.0`，
  端口 `${DOCKPEEK_PORT:-61001}:8000`，host 校验根用 `${DOCKER_ROOT}` / `${SYSDOCKER_ROOT}` 可覆盖
- `.gitignore` 排除 `qc-test/`（含明文 sudo 密码与 3.4M 截图）、`data/`、`*.db`、`.env`、`__pycache__`
- `.env.example` 的 `USERNAME=otones` / `PASSWORD=123456` 改为 `admin` / `change_me` 占位（原来是本地实际值）
- 保留 `_src/LICENSE`（上游 MIT，Copyright dockpeek）；`_src/` 内上游原样代码 + 8 个新增文件、
  9 个 `RADAR-FORK` 改动点，README 末尾列明

---

## 2026-12-14 00:20 — v1.3：Dockpeek 自己进「上游更新」视图（1.3.0）

### 改动
- `radar/seed.py` 的 `dockpeek` 条目：`enabled` 0 → 1、`repo_kind` upstream → fork，
  补 `image: dockpeek-radar:1.3.0`、`tag_prefix: v`、`strategy: release`、`baseline_ref: v1.7.3`、
  `probe: exec → sh -c 'echo $VERSION'`（pattern 保留 `-radar.N` 后缀，页面可见补丁级）
- 版本号：镜像 `dockpeek-radar:1.3.0`，build arg `VERSION` `1.7.3-radar.5` → `1.7.3-radar.6`
- 三份 compose（根 / prod / staging）同步 tag

### 验收（MePro 61001，1.3.0，Edge + Playwright）
- 上游视图 4 行：nexttodo 落后 1 · rust-srec 落后 1 · **Dockpeek 已最新** · QuickCut 已最新；tab 计数 2
- Dockpeek 行：`二开 · 基础 · dockpeek-radar:1.3.0 · dockpeek/dockpeek 已最新 v1.7.3 · 1/1`
- 详情弹窗：`本地 v1.7.3-radar.6 → 最新 v1.7.3`、基线 v1.7.3、04 风险「薄壳」+ 04 段全部正常
- `POST /radar/api/check` → counts `{current 2, updated 2, error 0, stale 0}`；deploy 全 `ok`
- 0 pageerror / 0 console.error
- 截图 `qc-test/up-01-list.png`、`up-02-detail.png`

### 注意
- staging（61006）与 prod 共用 `/vol1/1000/docker/dockpeek-radar/data`，两个实例抢 flock 时只有先启动的
  那个跑调度；staging 验证时改用 `POST /radar/api/check` 手动触发。验证完 staging 已 `down` 删除

---

## 2026-12-19 11:52 — v1.4：自动更新重建保留 healthcheck（1.4.0）

### 改动
- `_src/dockpeek/update_manager.py` `extract()` 增加 `'healthcheck': self.config.get('Healthcheck')`，
  `containers.create()` 重建时带上；`_recreate_container`（依赖容器）共用，一并生效
- 版本：镜像 `dockpeek-radar:1.4.0`，build arg `VERSION` `1.7.3-radar.6` → `1.7.3-radar.7`，
  seed 中 dockpeek 的 image 同步
- 三个容器补回健康检查：ani-rss / ani-rss-qb 按 compose 既有探针 force-recreate；
  karakeep-proxy 在 `/vol1/1000/docker/karakeep/docker-compose.yml` 的 proxy 段新增
  `wget -q -O /dev/null http://127.0.0.1:80/`（备份 `.bak-20261219-hc`）

### 验收
- staging 端到端：带 `--health-cmd "nginx -t"` 的临时容器走 `ContainerUpdater.update(force=True)`
  → 重建后 `Config.Healthcheck` 与 labels 保留
- 61001 浏览器实测：30 行，29 行「健康」，1 行 `mirobody-mirobody_init-1`「已退出」（一次性 init 容器），0 错误
- 三个容器均 `Up (healthy)`
