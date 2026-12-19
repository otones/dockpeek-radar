# dockpeek-radar 设计方案（dockpeek 二开）

> 目标：把「上游更新雷达 + 二开清单 + 资产台账」并入 dockpeek，UI 完全延续 dockpeek；
> 废弃 repo-watch 自建前端与自建的 docker 读取层。
> 基线：dockpeek v1.7.3（commit `d506f3a`，MIT），与线上 61001 容器镜像 revision 完全一致。

---

## 1. 为什么 fork 而不是继续自建

| 能力 | dockpeek 已有 | repo-watch 现状 |
|---|---|---|
| 容器清单 / 状态 / 端口 / compose stack | ✅ `/data`，含 labels、端口链接 | 自己读 docker.sock 重写一遍 |
| 镜像更新检查 | ✅ tag digest 比对 + 一键更新容器 | 无（也不需要） |
| 日志流 / prune / 多主机 / 导出 JSON | ✅ | ❌ |
| 登录、主题（system/light/dark）、列显隐+拖拽+持久化 | ✅ 完整列系统 | ❌ 自造表头 |
| 上游 GitHub release 追踪 | ❌ | ✅ tag_prefix / 基线 / 探针 |
| 二开清单（改动文件、合并步骤、风险） | ❌ | ✅ |
| 资产台账（分类字段、compose 路径、GitHub 源） | 部分（stack / source label） | ✅ 19 项目/24 容器 |

结论：dockpeek 提供壳与容器域，repo-watch 提供「上游版本域」。二开只补后者，前端不重写。

**许可**：MIT，可私有二开，保留 `LICENSE` 与原版权声明；`FORK.md` 注明修改范围。

---

## 2. 二开边界（为可 rebase 而设计）

### 2.1 新增文件（与上游零冲突）

```
dockpeek/radar/__init__.py      Blueprint 注册与路由
dockpeek/radar/store.py         SQLite：project / release_cache / check_run / check_item
dockpeek/radar/github.py        releases|tags 抓取，ETag 条件请求，tag_prefix 过滤，排除 prerelease
dockpeek/radar/probe.py         本地版本探针（file / exec / image_tag）+ 部署漂移
dockpeek/radar/checker.py       落后计算、基线前移、6h 调度（threading，不加依赖）
dockpeek/radar/seed.py          19 项目台账 + 4 个二开项目（由 repo-watch 迁移）
dockpeek/templates/_radar.html  雷达视图与详情弹窗（Jinja include）
dockpeek/static/js/modules/radar.js          数据拉取与交互
dockpeek/static/js/modules/radar-renderer.js 行/弹窗渲染
dockpeek/static/css/radar.css                仅 3 个新类：.radar-dot .radar-behind .radar-line
tests/test_radar_*.py
patches/                         每次跟版后 git format-patch 存档
```

### 2.2 改动文件（全部收敛为小块，附 rebase 冲突处理）

| 文件 | 改动 | 规模 |
|---|---|---|
| `dockpeek/__init__.py` | `app.register_blueprint(radar_bp)` | 2 行 |
| `run.py` | `radar.store.init()` + `radar.checker.start_scheduler()` | 3 行 |
| `dockpeek/templates/index.html` | ①标题右侧加视图切换 ②thead 加 2 个 `<th>` ③行模板加 2 个 `<td>` ④列菜单加 2 项 ⑤`{% include '_radar.html' %}` | 5 块 |
| `dockpeek/static/js/modules/constants.js` | `COLUMN_MAPPINGS` 加 `category` / `upstream` | 2 行 |
| `dockpeek/static/js/modules/cell-renderer.js` | 2 个 case 调用 radar-renderer | 1 块 |
| `dockpeek/static/js/modules/filters.js` | 搜索语法加 `#分类` / `behind:` / `upstream:` | 1 块 |
| `dockpeek/static/js/app.js` | `import './modules/radar.js'` | 1 行 |
| `Dockerfile` / `requirements.txt` | 复用现依赖（Flask/docker/packaging 够用） | 0 |

原则：**不改 dockpeek 现有函数体**，只做注册与挂载点插入；每处插入加 `{# RADAR-FORK #}` / `// RADAR-FORK` 标记，rebase 时按标记定位。

---

## 3. 数据模型（`/data/radar.db`，新挂载卷）

```sql
project(
  key TEXT PK,            -- nexttodo / rust-srec / sensevoice / frame-pick ...
  title, repo,            -- GitHub slug: hua0512/rust-srec
  repo_kind,              -- upstream | fork | self
  image,                  -- 容器镜像（含 tag）
  tag_prefix,             -- 例如 rust-srec-v；monorepo 混 tag 时必填
  category,               -- 基础 / 视音频 / 金融 / 偶活 / 资讯 / 其他（字段，不做分组）
  function,               -- 一句话功能
  compose_path,           -- 宿主绝对路径，校验存在性
  containers JSON,        -- 关联容器名数组
  strategy,               -- releases | tags
  baseline_ref, baseline_at,  -- 已合入的上游版本（状态，seed 永不覆盖）
  ignore_ref,             -- 主动忽略的版本
  risk, risk_label, risk_note,
  probe JSON,             -- {type: file|exec|image_tag, ...}
  touched_files JSON, steps JSON,
  updated_at
)
release_cache(repo PK, etag, fetched_at, payload JSON)
check_run(id PK, started_at, finished_at, ok, total, behind, errors, scope)
check_item(run_id, project_key, local_ref, latest_ref, behind, deploy_state, note)
```

内容/状态分离沿用 repo-watch 已验证的规则：`title/repo/tag_prefix/category/risk/touched_files/steps/probe` 以 `seed.py` 为准，每次启动覆盖；`baseline_ref/at`、`ignore_ref` 是用户状态，永不覆盖。

---

## 4. 后端接口（均 `conditional_login_required`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/radar/api/projects` | 项目列表：本地 ref、最新 ref、落后数、容器运行态、部署漂移、最近检查时间 |
| POST | `/radar/api/check` | body `{scope:"all"|key}`，后台线程检查，返回 `job_id` |
| GET | `/radar/api/check/status` | 进度：`done/total/current`，供 dockpeek 现有进度弹窗复用 |
| GET | `/radar/api/projects/<key>` | 详情：release 时间线（近 5 条）、二开清单、风险、探针结果 |
| POST | `/radar/api/projects/<key>/baseline` | 前移基线到最新（或指定 ref） |
| POST | `/radar/api/projects/<key>/ignore` | 忽略某 ref |
| GET | `/radar/api/assets` | 资产语义索引：按容器名给分类 / 功能 / 规范告警 / compose 项目；另返回无容器的孤儿项目（v1.1 取代 `/inventory`） |

**与 dockpeek 原接口严格分工**：
- `POST /check-updates` = 镜像层（pull 比对 digest）→ 决定「容器该不该重建」
- `POST /radar/api/check` = 上游版本层（GitHub release）→ 决定「二开该不该重新合入」

两个按钮、两套缓存、互不阻塞。文档与 tooltip 里统一叫「镜像更新」和「上游版本」。

---

## 5. UI 规范（延续 dockpeek，不引入新设计语言）

### 5.1 沿用，不重做
- 壳：`container mx-auto bg-white rounded-lg shadow-xl`，顶栏 logo + Running only + 刷新 + Check + Logout 原样
- 字体 Inter、圆角 `rounded-lg`、`shadow-xl`、蓝 `blue-500/600` 主色
- 现有组件：`toggle-switch`、`modal-overlay/modal-content`、`column-menu`、`status-*` 彩色文字、端口蓝药丸 `bg-blue-50 text-blue-600`、镜像灰 chip `bg-gray-100`
- 表格：同一个 `#main-table`，横向滚动即窄屏方案（dockpeek 本来如此，不另做移动布局）
- 主题：新元素全用 Tailwind 语义类，浅/深两套自动生效

### 5.2 视图切换（v1.1 已改，见 §10）
分段按钮两项：`容器` / `上游`，写入 hash，刷新保持。
原第三项 Inventory 已删除 —— 台账并入容器表，理由与字段归处见 §10。

### 5.3 新增列（进列菜单，可拖拽排序、可隐藏，沿用 localStorage）
| 列 | 内容 | 样式 |
|---|---|---|
| `Category` | 色点 + 分类短名 | 灰点=基础、红=视音频、琥珀=金融、紫=偶活、绿=资讯；点击=按分类筛选 |
| `Function` | 项目功能一句话 | 12px 灰字单行省略，title 给全文 |
| ~~`Upstream`~~ | 不做成容器列，改为详情弹窗一行 | 见 §10.4 |
| ~~`Compose`~~ | 不做成列 | 栈列 title + 详情弹窗「Compose 文件」行 |

### 5.4 徽标语义（同一图标语言）
- 橙色箭头（现有 `update-indicator`）= 镜像可更新
- 红色 `!`（新增 `radar-badge`，同尺寸 20px、同 hover）= 上游有新版本未合入
- 两者可同时出现；点击分别进入「更新容器」与「查看二开清单」

### 5.5 详情弹窗（复用 modal，不新造抽屉）
`modal-content` 三段，标题 `01 / 02 / 03` 小标：
1. **版本**：本地 `ref` → 最新 `ref`，落后 N；release 时间线 3 条（tag + 日期 + 链接）
2. **二开清单**：改动文件（mono 行内 chip）+ 合并步骤（有序列表）+ 风险标签（红/黄/灰）
3. **动作**：前移基线 / 忽略此版本 / 复制步骤 / 打开上游 release —— 按钮沿用 `modal-cancel-button` 与 `green-ok-button`

### 5.6 搜索语法扩展（沿用 dockpeek 的 token 风格）
现有：`name`、`:3420`、`:free 8000`、`#tag`
新增：`#基础`（分类）、`behind:>0`（落后）、`upstream:owner/repo`

---

## 6. 部署与迁移

**已定决策**（2026-12-13）：
1. **直接替换 61001 的 dockpeek** —— 只保留一个实例，容器管理与雷达合一。开发期先在 61006 起 staging（repo-watch 同时下线），P4 验收后把 61001 切到二开镜像并删除 staging。
2. **镜像层检查保留，可开关** —— 默认开，`RADAR_IMAGE_PULL=false` 关闭。
3. **品牌保留 dockpeek**，标题右侧加小副标 `radar`，跟版时前端改动最小。

```
/vol1/1000/SYS/Docker/Dockpeek/          # 原 compose 目录已缺失，需重建
  docker-compose.yml                      # image: dockpeek-radar:1.0.0
  data/                                   # radar.db + release 缓存（新卷）
镜像：dockpeek-radar:1.0.0
端口：61001（替换现 dockpeek；staging 期临时用 61006）
挂载：
  /var/run/docker.sock            # 需读写：一键更新容器 / 日志
  /vol1/1000/docker:ro            # 探针读源码、校验 compose
  /vol1/1000/SYS/Docker:ro
  ./data:/data
env：SECRET_KEY、USERNAME、PASSWORD、TZ、GITHUB_TOKEN（可选）、
     RADAR_INTERVAL_H=6、RADAR_HTTP_TIMEOUT=20、RADAR_GAP_S=2、
     RADAR_IMAGE_PULL=true（false 则只做本地 digest 比对，不 pull）
```

替换 61001 的注意点：
- 原 `compose` 文件已随目录删除，容器只剩 `com.docker.compose.project.config_files` 标签指向旧路径 → 必须**重建 compose 再 `up -d`**，否则只能 `docker rm` 重建，会丢标签与依赖
- 现容器只有 `docker.sock` 一个挂载；新 compose 需补 `data`、`/vol1/1000/docker:ro`、`/vol1/1000/SYS/Docker:ro`
- 替换后 `61006` 的 repo-watch 一并下线，避免两套台账并存

迁移数据：
1. `repo-watch/app/db.py` 的 4 个 SEED（nexttodo / rust-srec / sensevoice / frame-pick）→ `radar/seed.py`
2. `DESIGN-INVENTORY.md` 的 19 项目 / 24 容器 / 5 分类 → `seed.py` 台账段（保留三个已查出的不一致：Tr-2 端口规范缺失、dockpeek compose 已删、frame-pick project 名为 `src` → `ALIAS`）
3. 端口 61001 的 dockpeek 原容器先保留并存，验收后由你决定是否下线

---

## 7. 实施顺序（每步可独立验收）

| 阶段 | 内容 | 验收 |
|---|---|---|
| P0 骨架 | clone → 注册 blueprint → 空视图 → 构建部署 61006 | dockpeek 原功能零回归；三视图可切 |
| P1 台账 | store + seed + inventory API + Category/Compose 列 | 19 项目 24 容器全在，分类可筛选搜索 |
| P2 雷达 | github + probe + behind + Upstream 列 + 红徽标 | 4 个二开项目落后数与 repo-watch 一致 |
| P3 详情 | 三段弹窗 + 基线/忽略 + 复制步骤 | 基线前移后不再报落后；部署漂移可见 |
| P4 收尾 | 深浅主题、1440/1080/420、回归更新/日志/prune、文档 | 0 4xx/5xx、0 横向滚动溢出、截图留档 |

---

## 8. 风险与对策

| 风险 | 对策 |
|---|---|
| 上游迭代快，rebase 冲突 | 只挂 6 处、全部标记；`patches/` 记差异；半年跟一次版 |
| 两个「检查」按钮混淆 | 文案区分 + tooltip；两套结果分列显示，不合并数字 |
| GitHub 60/h 限额 | ETag 条件请求 + 6h 调度 + 可选 token（5000/h） |
| dockpeek 检查会真拉镜像 | `RADAR_IMAGE_PULL=false`，雷达只用 GitHub，不 pull |
| 容器更新后忘记合二开 | 弹窗把「改动文件 + 步骤」放在更新按钮旁边，一键复制 |
| 分类与端口规范漂移 | Inventory 视图标出「规范外端口」「compose 不存在」并留提示 |

---

## 9. 与现方案的关系

- repo-watch 不再部署：61006 在 staging 期临时给二开版用，P4 切到 61001 后 61006 下线
- 不再维护第二套前端；`repo-watch/app/static/index.html` 冻结，仅作视觉对照
- 检查器核心（tag_prefix 过滤、基线、探针、部署漂移）**平移**到 `dockpeek/radar/`，不改算法

---

## 10. v1.1 单表化：台账并入容器表（2026-12-13 定稿）

### 10.1 三视图站不住的理由

台账 6 列里，有 4 列是容器表已有信息的重排：

| 台账列 | 与容器表的关系 |
|---|---|
| 项目 | 容器行的「名称 / 栈」 |
| 端口 | 端口列，一字不差 |
| 容器数 | 就是该项目的行数 |
| Compose | 栈列已经是 compose project 名 |

真正新增的只有 **分类** 和 **功能** 两个字段。

`Compose` 路径列更是零信息：值恒为 `<目录>/docker-compose.yml`，目录已由栈列的项目名确定。有用的其实是另外两件事 ——「属于哪个 compose 项目」（栈列）和「这个文件是否还在」（诊断，不是一个维度）。为此单开一列等于用一格宽度重复三次同一件事。

代价是实的：两套行渲染、两套搜索语法、两套统计口径，19 行台账还要和 23 行容器表人工对账。

### 10.2 结论：台账是容器行的三个附加物，不是一种新对象

| 台账字段 | 归处 |
|---|---|
| 项目名 | 栈列（compose project）+ 容器名，不再重复 |
| 分类 | 新列，容器表第 3 列 |
| 功能 | 新列，容器表第 4 列 |
| 端口 / 容器数 | 已有，不重复实现 |
| compose 路径 | 删列 → 栈列 `title` + 容器详情里的「Compose 文件」行 |
| 规范告警 | 分类格角标（`title` 列原因） |

视图 3 → 2：**容器 / 上游**。

### 10.3 容器表的新面孔

列序：名称 · 栈 · **分类** · **功能** · 服务器 · 端口 · Traefik · 镜像 · 标签 · 状态 · 日志

- **分类**（88px）：8px 色点 + 短名（基础 / 视音频 / 金融 / 偶活 / 资讯 / 其他）。点一下 = 按该分类筛选（搜索框写入 `#视音频`），再点取消 —— 沿用 dockpeek 点 tag 的交互，不新造筛选器
- **功能**（`minmax(0,260px)`）：12px 灰字单行省略，`title` 给全文；功能是项目级的，多容器项目共享同一句，容器自身角色由名称 / 服务名体现
- 两列都进列菜单：可拖拽、可隐藏、localStorage 持久化，与原生 9 列同权
- 非本机 server（Swarm 等）：两列留空，不臆测
- **告警角标**：分类格右上 6px 黄点，`title` 列出三种原因 —— 无 compose（docker run 起）/ compose 文件不存在 / 端口 N 未写入规范；搜索 `warn:1` 可筛
- 排序：分类列可排序（v1.2 起，见 §11），功能列不排 —— 功能是一句话，排序没有意义。分类型排序不改 `/api/containers`，由前端按资产索引折算成固定次序

### 10.4 上游仍然不做成容器列

镜像 digest 与上游 release 是两件事，同一行放橙色箭头 + 红色 `!` 会被读成同一件事，这一点从第一版就没变。上游留在 Upstream 视图：一行 = 一个项目，带合并步骤、基线、忽略动作，是「待办」而不是「资产」，粒度和容器表不同（一个项目 1–3 个容器）。

折中：容器详情弹窗加一行「上游」——`owner/repo · 最新 v0.9.1 · 落后 1`，点击进该项目上游详情。要从容器跳上游，有这个入口就够了。

### 10.5 接口

`GET /radar/api/assets`（替代 `/radar/api/inventory`，60s 缓存不变）：

```json
{
  "ok": true,
  "generatedAt": "2026-12-13T11:20:00+08:00",
  "stats": { "containers": 23, "categorized": 23, "warned": 1, "orphans": 1 },
  "byContainer": {
    "rust-srec": {
      "key": "rust-srec", "category": "media", "categoryLabel": "视音频",
      "function": "抖音直播录制 + 后处理流水线（二开）",
      "warn": [], "composeProject": "rust-srec",
      "composePath": "/vol1/1000/docker/rust-srec/docker-compose.yml"
    }
  },
  "orphans": [{ "key": "sensevoice", "title": "SenseVoice", "reason": "容器已卸载，enabled=0" }]
}
```

- 合并键用**容器名**：`com.docker.compose.service` 在同项目多副本时不唯一
- `orphans` = 有语义但当前没有容器的项目，不进表，只留在接口里，供上游视图和以后恢复
- 前端拿一次 `assets`，行渲染时按容器名查 `byContainer`，缺省显示 `—`（未登记），不编造

### 10.6 无容器项目的去处

容器表没有它的行，就不出现 —— 这是单表化的必然代价。要在上游视图看到它，`enabled=1` 即可；sensevoice 目前停用，正好落在 `orphans` 里，不丢信息。

### 10.7 删掉的东西

- 视图 tab「资产台账」、`#view-inventory`、`renderInventory` / `invRow` / `invMatch`
- `inventory.py` 的 `categories[]` 分类分组输出（改为 `byContainer` 索引），`stats` 保留容器数 / 分类覆盖 / 告警数
- `.inv*` / `--invcols` 等台账专用样式与窄屏规则

### 10.8 验收（已实现 1.1.1）

- 23 行容器每行都有分类与功能，0 行空白；19 项目语义全覆盖
- 点分类 → 搜索框出现 `#视音频`，剩余行数 = 该项目容器数；再点恢复全量
- `warn:1` 命中数 = `stats.warned`（现仅 idol-calendar「无 compose」1 项）
- 列隐藏 / 拖拽 / 顺序刷新后保持；深浅主题下色点与角标可读
- 0 pageerror / 0 个 4xx；1440 / 1080 / 430 无整页横向滚动（表内横向滚动是 dockpeek 原行为）

---

## 11. v1.2：分类可排序 + 容器详情页（2026-12-13）

### 11.1 分类排序

不碰 dockpeek 的 `/api/containers`，也不引第三方表格库：`分类` 表头加 `sortable-header`，
排序时前端把容器名换成分类名次再比。

- 次序固定为 seed 的分类序（基础 0 · 视音频 1 · 金融 2 · 偶像 3 · 资讯 4 · 其他 5 · 未登记 9），
  不是按中文 label 排 —— 按字面排会让「基础」掉到「资讯」后面
- 同分类内保持原有次序（`Array.sort` 稳定），点第二下反向
- 资产索引未加载完时全为 9，等于不抖动；加载完由 radar.js 触发一次 `updateDisplay()` 自动归位
- 功能列不参与排序：一句话文本排序无可读性

### 11.2 容器详情页

入口：容器名前 `ⓘ`（常驻，绝对定位，不撑行高）。复用上游详情同一个 `#radar-modal`，
不新造抽屉、不加路由 —— 「页」指一屏能读完的一页，不是新 tab 新 URL。

内容顺序 = 判断一个容器「碰了什么」的顺序：

| 段 | 内容 | 数据来源 |
|---|---|---|
| 01 项目 | 项目名 / 功能 / 仓库（GitHub 链接 + 上游·二开·自建）/ 上游版本（最新·落后·基线·检查时间）/ 端口规范 / 同栈容器 / 规范告警 / 说明 / 部署漂移 | `radar.db` + `seed.py` |
| 02 挂载的文件夹 | 宿主机路径 → 容器内路径、绑定类型（目录/文件/数据卷）、读写或只读、能否经 /host 只读根校验到 | `.Mounts` + `host_exists/host_kind` |
| 03 端口与网络 | `61001 → 8000/tcp`（同端口多绑定地址合并）、网络名 + 容器 IP、特权模式 | `.NetworkSettings` / `HostConfig` |
| 04 运行 | 状态与健康、启动时间与已运行时长、创建时间、重启策略、镜像与 image id、12 位容器 ID、环境变量项数、compose 文件 + 是否还在 + 工作目录 | `.State` / `.Config` / compose labels |

刻意不做：

- **环境变量只给项数，不给键值** —— 详情页不是泄密面板
- 不给 `docker top` / 实时 CPU：那是 dockpeek 原有点击日志与刷新节奏的事，不重复
- 不做独立 URL：容器名不是稳定主键（重建即换 ID），深链收益小于维护成本

### 11.3 接口

`GET /radar/api/containers/<name>`（`conditional_login_required`）：

```json
{ "ok": true,
  "container": { "name":"dockpeek", "id":"6cbed317d713", "image":"dockpeek-radar:1.2.0",
                 "state":"running", "health":"healthy", "started":"…", "created":"…",
                 "restart":"unless-stopped", "networkMode":"bridge", "privileged":false,
                 "ports":[{"container":"8000/tcp","host":"61001","ip":""}],
                 "networks":[{"name":"bridge","ip":"172.17.0.2"}],
                 "mounts":[{"type":"bind","source":"/vol1/1000/docker/dockpeek-radar/data",
                            "dest":"/data","mode":"rw","rw":true,"exists":true,"kind":"dir"}],
                 "labels":{…}, "envCount":12 },
  "project": { "key":"dockpeek", "categoryLabel":"基础", "repo":"dockpeek/dockpeek",
               "repoUrl":"https://github.com/dockpeek/dockpeek", "composeExists":true,
               "upstream":{"latest":"v1.7.3","behind":0,…}, "deploy":{…}, … } }
```

- 事实来自 daemon（`probe.container_facts`），语义来自同一份 seed/DB（`inventory.project_entry`），
  所以详情与它所在那一行永不打架
- `exists` / `kind` 只对 bind 挂载有意义（volume 在宿主路径不可见，返回 null，不猜）
- compose 路径与挂载路径都按 `/host/docker`、`/host/sysdocker` 两个只读根校验，不在根内返回 null
- 容器不存在返回 404，前端在该位置显示错误行，不弹第二个 modal

### 11.4 验收（1.2.0，MePro 61001，Edge + Playwright）

- 分类升序：基础 ×6 → 视音频 → 金融 → 偶像 → 资讯 ×4，名次单调；降序为严格逆序
- 详情：6 个挂载的 `ai-goofish-monitor-app` 全部列出，`.env` 标「文件」、目录标「目录」、
  `/var/run/docker.sock` 标「路径」（不在校验根内）；compose 文件「在」；端口 61212 两处绑定地址合并成一条
- 深色主题可读；430px 挂载表转卡片式，整页无横向滚动（`scrollWidth=430`）
- 0 pageerror、0 console.error、0 个 4xx
- 截图 `qc-test/mg-final-01.png`、`det-01-sorted.png`、`det-05-top.png`、`det-06-bottom.png`、`det-07-dark.png`、`det-08-mobile.png`

---

## 12. v1.3：Dockpeek 自身进上游视图（2026-12-14）

上游视图此前只有 nexttodo / rust-srec / quickcut —— `seed.py` 里 `dockpeek` 的 `enabled` 是 0，
它只作为容器表台账存在。现在补成 1，并配齐探针：

| 字段 | 值 | 理由 |
|---|---|---|
| `repo_kind` | `fork` | 我们确实改了源码（radar 蓝图 + 前端 fork 点），标「二开」比「上游」准确 |
| `image` | `dockpeek-radar:1.3.0` | 部署漂移检测用：容器 ImageID 与同 tag 当前指向比对，build 了没 recreate 会报 `stale` |
| `tag_prefix` / `strategy` | `v` / `release` | 上游发 GitHub Release（v1.7.3 起） |
| `baseline_ref` | `v1.7.3` | 我们 rebase 到的那一版；与 `baseline_note` 的 d506f3a 对应 |
| `probe` | `exec`：`sh -c 'echo $VERSION'`，pattern `^(\d+\.\d+\.\d+[-\w.]*)`，prefix `v` | 镜像里 `ENV VERSION` 就是上游版本号，容器内直接读 |

为什么 **不用 image_tag**：镜像 tag 是 `1.3.0`，那是二开自己的发布号，与上游 `v1.7.3` 是两套号，
混用会让「落后 N」变成噪声。为什么 **pattern 保留 `-radar.6` 后缀**：页面要能看出部署的是哪一个补丁级，
弹窗显示「本地 v1.7.3-radar.6 → 最新 v1.7.3」。

代价（有意）：带 `-radar` 的本地 ref 不在上游 release 列表里，`checker` 不会自动前移基线 ——
rebase 到 v1.8.x 后要点一次「基线前移」，而不是让二开标签冒充上游版本。

验收（MePro 61001，1.3.0）：上游视图 4 行（nexttodo 落后 1、rust-srec 落后 1、Dockpeek 已最新、
QuickCut 已最新），tab 计数 2；Dockpeek 行 `二开 · 基础 · dockpeek-radar:1.3.0 · dockpeek/dockpeek
已最新 v1.7.3 · 1/1`；详情弹窗「本地 v1.7.3-radar.6 → 最新 v1.7.3，基线 v1.7.3」；0 前端错误。
截图 `qc-test/up-01-list.png`、`up-02-detail.png`。


---

## 13. v1.4：自动更新重建保留 healthcheck（2026-12-19）

现象：ani-rss、ani-rss-qb 在 compose 里写了 `healthcheck`，却显示「运行中」；原因是它们
5 天前被 dockpeek 的自动更新重建过一次。`update_manager.ContainerConfigExtractor.extract()`
只搬运 name/hostname/user/working_dir/labels/env/cmd/entrypoint/binds/ports/network_mode/
restart_policy/privileged/cap_add/cap_drop/devices/security_opt，唯独漏了 `Config.Healthcheck`，
`containers.create()` 又不会从旧容器继承配置，于是新容器没有探针，状态从「健康」退回「运行中」。

修复：

- `extract()` 增加 `'healthcheck': self.config.get('Healthcheck')`（inspect 里的纳秒值原样透传给
  docker-py `containers.create(healthcheck=...)`）。`_perform_update` 与 `_recreate_container`
  （依赖容器）共用该提取器，两条重建路径一并生效。
- 旧容器未定义健康检查时值为 `None`，被 `_create_and_start` 的 `clean_config` 过滤，行为不变；
  镜像自带 `HEALTHCHECK` 时仍走镜像默认。
- 补回三个容器的健康检查：ani-rss、ani-rss-qb 的 compose 本就带探针，重新 `compose up -d
  --force-recreate` 即可；karakeep-proxy（nginx）在 `karakeep/docker-compose.yml` 的 `proxy`
  段新增 `wget -q -O /dev/null http://127.0.0.1:80/`（30s/5s/3 次，先备份 `.bak-20261219-hc`）。
- 验证：在 staging 里用带 healthcheck 的临时容器跑 `ContainerUpdater.update(force=True)`，
  重建后 `Config.Healthcheck` 与 labels 原样保留；61001 容器表 29 个运行中容器全「健康」。
