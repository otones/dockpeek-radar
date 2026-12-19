# dockpeek-radar（dockpeek 二开）

基于 [dockpeek/dockpeek](https://github.com/dockpeek/dockpeek) v1.7.3（commit `d506f3a`，MIT）。
在原版之上加入「上游版本雷达 + 二开清单 + 资产台账」，其余（容器总览、镜像更新、日志、
prune、多主机、主题、列系统）保持原样。

## 改了什么

新增（与上游零冲突）：

```
dockpeek/radar/__init__.py   /radar/api/* 蓝图
dockpeek/radar/store.py      SQLite：项目、release 缓存、检查记录
dockpeek/radar/github.py     GitHub releases/tags + ETag 缓存 + tag_prefix 过滤
dockpeek/radar/probe.py      本地版本探针（file/exec/image_tag）+ 部署漂移
dockpeek/radar/checker.py    落后计算、基线自动前移、6h 调度（flock 单实例）
dockpeek/radar/inventory.py  docker.sock 实时资产台账
dockpeek/radar/seed.py       19 项目台账（4 个 enabled 进上游视图，含 Dockpeek 自身）+ 5 个二开项目的清单
dockpeek/templates/_radar.html
dockpeek/static/js/modules/radar.js      上游视图 + 上游详情弹窗
dockpeek/static/js/modules/assets.js     资产索引（分类/功能/告警）查询层
dockpeek/static/js/modules/container-detail.js  容器详情页（挂载/端口/GitHub/compose）
dockpeek/static/css/radar.css
```

改动（均为小块，检索 `RADAR-FORK` 即可定位）：

| 文件 | 改动 |
|---|---|
| `dockpeek/__init__.py` | 注册 radar 蓝图 + 启动调度 |
| `dockpeek/templates/index.html` | 视图切换、包裹 containers 控件、include `_radar.html`、引入 radar.css |
| `dockpeek/static/js/app.js` | `import './modules/radar.js'` + `container-detail.js` |
| `dockpeek/static/js/modules/cell-renderer.js` | 分类/功能两格渲染 + 名称后详情按钮 |
| `dockpeek/static/js/modules/table-renderer.js` | 渲染分类/功能两格 |
| `dockpeek/static/js/modules/filters.js` | 搜索语法 `#分类`/`warn:1`、分类列排序 |
| `dockpeek/static/js/modules/column-order.js` | 新列按邻居插入旧 localStorage 顺序 |
| `dockpeek/update_manager.py` | 重建容器时带上旧容器的 `Healthcheck`（否则自动更新会把健康检查丢掉） |
| `Dockerfile` | pip 走国内镜像（`PIP_INDEX_URL`） |

## 跟版（rebase 上游）

```bash
git remote add upstream https://github.com/dockpeek/dockpeek.git
git fetch upstream && git rebase upstream/main
grep -rn "RADAR-FORK" dockpeek/   # 冲突只在这几处
git format-patch -1 --stdout > patches/$(date +%Y%m%d).patch
```

`index.html` 的四处挂载点各带 `{# RADAR-FORK #}` 注释，冲突时保留两侧、把 radar 块放到
原表之后即可。

## 部署

`docker-compose.prod.yml`：镜像 `dockpeek-radar:1.4.0`，端口 61001，挂载
`data` / `docker.sock:rw` / 两个源码只读根。

```bash
cd /vol1/1000/SYS/Docker/Dockpeek && sudo docker compose up -d --force-recreate
```

## 两套「更新」语义（别混）

| 入口 | 数据源 | 结论 |
|---|---|---|
| 顶栏 Check for updates | 拉同名 tag 比 digest | 容器镜像旧了，要重建 |
| Upstream 视图 Check upstream | GitHub release + 本地探针 | 上游发版了，二开要重新合入 |

## License

MIT，原版权见 `LICENSE`。二开部分同许可。
