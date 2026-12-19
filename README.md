# dockpeek-radar

[dockpeek](https://github.com/dockpeek/dockpeek) 的二开版：给单机/多主机的容器面板加上
**「这个容器归哪个项目、是什么分类、上游发版落后几版」** 这层语义，其余交互保持原版。

基于 dockpeek **v1.7.3**（commit `d506f3a`，MIT）。改动清单与 fork 点见 [`FORK.md`](FORK.md)，
设计取舍见 [`DESIGN.md`](DESIGN.md)，逐日进展见 [`DEVLOG.md`](DEVLOG.md)。

## 加了什么

**容器表**

- 新增 `分类`、`功能` 两列：值来自 `dockpeek/radar/seed.py` 的台账（按容器名匹配），
  分类可点选筛选、可按固定序（基础 → 视音频 → 金融 → 偶活 → 资讯 → 其他）排序
- 顶部汇总行：`23 个容器 · 18 个项目 · 分类 23/23 · 1 项规范告警`
- 搜索框支持 `#分类`（如 `#金融`）与 `warn:1`（只看规范告警），普通词也匹配分类/功能
- 容器状态列中文化，并按 Docker healthcheck 区分「健康 / 启动中 / 不健康 / 运行中」

**容器详情**（容器名后 `ⓘ`，复用原版详情 modal）

| 段 | 内容 |
|---|---|
| 01 项目 | 仓库 GitHub 链接、上游最新版 / 落后版本数、基线、端口规范、同栈容器、规范告警、部署漂移 |
| 02 挂载的文件夹 | 宿主机路径 → 容器内路径、类型（目录 / 文件 / 数据卷）、读写或只读、能否经只读根校验到 |
| 03 端口与网络 | `61001 → 8000/tcp`（同端口多绑定地址合并）、网络与容器 IP、特权模式 |
| 04 运行 | 状态与健康、启动/创建时间、重启策略、镜像与容器 ID、compose 文件是否还在与工作目录 |

环境变量只给项数不给值；不做实时 CPU/top，也不给容器详情做独立 URL。

**上游雷达**

- 定时（默认 6h）抓 GitHub releases，计算每个项目的 `落后 N`（红）——
  与原版「镜像 digest 可更新」（橙箭头）严格分开：一个是代码没合入，一个是镜像没拉新
- 基线可手动前移 / 忽略某个版本；上游详情弹窗给版本、改动文件、合并步骤、风险提示
- **Dockpeek 自己也在列**：`exec` 读容器内 `$VERSION`（如 `1.7.3-radar.7`），与自己二开的上游仓库比版本

## 目录

```
_src/                        完整上游源码树（构建入口 _src/Dockerfile，前端是预编译 Tailwind + ES 模块）
_src/dockpeek/radar/         新增的雷达/台账/检查蓝图（与上游零冲突）
_src/dockpeek/static/js/modules/{assets,container-detail}.js  新增前端模块
_src/dockpeek/static/css/radar.css                            新增样式
docker-compose.yml           从本仓库构建并运行（端口 61001）
docker-compose.prod.yml      本地实际部署用的 compose（预构建镜像，固定宿主机路径）
```

## 运行

```bash
cp .env.example .env      # 必须改 SECRET_KEY / USERNAME / PASSWORD
docker compose up -d --build
docker compose ps         # 打开 http://<host>:61001
```

- 需要挂 `/var/run/docker.sock`：容器列表、挂载、详情全部实时取自 daemon
- `GITHUB_TOKEN` 可选；不填则受 GitHub 匿名限流，雷达检查会慢一些
- 宿主机上的 `/vol1/1000/docker`、`/vol1/1000/SYS/Docker` 以只读方式挂到 `/host/docker`、`/host/sysdocker`，
  用来校验 compose 文件是否还在（路径不是这两个根时，详情里显示为「不在校验根内」而不是乱猜）
- 台账（`radar.db`）落在 `/data`，重建容器不丢；`RADAR_INTERVAL_H` 控制检查间隔

`.env.example` 里的 `USERNAME` / `PASSWORD` 是登录面板用的，**不要沿用示例值**。

## 许可

上游 dockpeek 为 MIT（见根 `LICENSE` 与 `_src/LICENSE`），本二开同样以 MIT 发布，版权声明中已追加二开部分。
`_src/` 内除下列新增/改动文件外均为上游原样代码：

- 新增：`dockpeek/radar/*`、`dockpeek/templates/_radar.html`、
  `dockpeek/static/js/modules/{radar,assets,container-detail}.js`、`dockpeek/static/css/radar.css`
- 改动：`dockpeek/__init__.py`、`dockpeek/get_data.py`、`dockpeek/templates/index.html`、
  `dockpeek/static/js/app.js`、`static/js/modules/{cell-renderer,filters,column-order,status-renderer}.js`

检索 `RADAR-FORK` 可定位全部改动点。
