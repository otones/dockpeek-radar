"""Live asset index: docker.sock facts joined with seed semantics.

The ledger is not a separate object any more. Every container row carries its
project's category, one-line function and any spec warning; the compose path is
diagnostic only (the project name already identifies the file).

Facts come from the daemon (60s cache). Semantics come from the project table so
the container list and the upstream radar share one source. Compose project name
is the join key; containers without compose labels fall back to their own name.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from . import probe, seed, store

CACHE_S = float(os.environ.get("RADAR_INVENTORY_CACHE_S", "60"))
ROOTS = [
    ("/vol1/1000/docker", Path(os.environ.get("HOST_DOCKER_ROOT", "/host/docker"))),
    ("/vol1/1000/SYS/Docker", Path(os.environ.get("HOST_SYS_ROOT", "/host/sysdocker"))),
]
ALIAS = {"src": "frame-pick"}

_cache: dict[str, Any] = {"at": 0.0, "raw": None, "groups": None}


def _iso(epoch: int | None) -> str | None:
    if not epoch:
        return None
    from datetime import datetime
    return datetime.fromtimestamp(epoch, store.TZ).replace(microsecond=0).isoformat()


def _compose_exists(path: str | None) -> bool | None:
    if not path:
        return None
    first = path.split(",")[0].strip()
    return host_exists(first)


def host_exists(path: str | None) -> bool | None:
    """Can the daemon-side path be reached through one of the read-only roots?"""
    if not path:
        return None
    for prefix, root in ROOTS:
        if path == prefix:
            return True
        if path.startswith(prefix + "/"):
            try:
                return (root / path[len(prefix) + 1:]).exists()
            except OSError:
                return None
    return None


def _ports(raw: list[dict] | None) -> list[dict]:
    by_host: dict[int, dict] = {}
    for p in raw or []:
        pub = p.get("PublicPort")
        if not pub:
            continue
        item = by_host.setdefault(pub, {"host": pub, "container": p.get("PrivatePort"), "protos": set()})
        item["protos"].add(p.get("Type", "tcp"))
    out = sorted(by_host.values(),
                 key=lambda x: (0 if 61001 <= x["host"] <= 61499 else 1, x["host"]))
    for x in out:
        x["protos"] = sorted(x["protos"])
    return out


def _in_doc(host: int, doc: str) -> bool:
    return str(host) in (doc or "")


def _collect(conn) -> tuple[list, dict]:
    if _cache["groups"] is not None and time.time() - _cache["at"] < CACHE_S:
        return _cache["raw"], _cache["groups"]

    raw = probe.client().api.containers(all=True)
    meta = {r["key"]: dict(r) for r in store.all_projects(conn)}
    groups: dict[str, dict] = {}
    for item in raw:
        labels = item.get("Labels") or {}
        name = (item.get("Names") or ["/unknown"])[0].lstrip("/")
        key = labels.get("com.docker.compose.project") or name
        g = groups.setdefault(key, {"key": key,
                                    "composePath": labels.get("com.docker.compose.project.config_files") or None,
                                    "workingDir": labels.get("com.docker.compose.project.working_dir") or None,
                                    "containers": [], "ports": []})
        ports = _ports(item.get("Ports"))
        for p in ports:
            if p not in g["ports"]:
                g["ports"].append(p)
        g["containers"].append({
            "name": name,
            "service": labels.get("com.docker.compose.service") or "",
            "state": item.get("State"),
            "status": item.get("Status"),
            "image": item.get("Image"),
            "ports": ports,
            "created": _iso(item.get("Created")),
        })

    for key, g in groups.items():
        mkey = ALIAS.get(key, key)
        m = meta.get(mkey)
        if not m:
            m = {"title": key, "category": "other", "port_doc": "", "function": "",
                 "repo": "", "repo_kind": "unknown", "note": ""}
        g["containers"].sort(key=lambda x: x["name"])
        warns = []
        if g["composePath"] is None:
            warns.append("无 compose（docker run 起的）")
        elif _compose_exists(g["composePath"]) is False:
            warns.append("compose 文件不存在")
        for p in g["ports"]:
            # BT 监听口、对外 API 口本来就在 61xxx 之外，只有"服务端口落在号段里却没登记"才算漂移
            if 61001 <= p["host"] <= 61499 and m["port_doc"] and not _in_doc(p["host"], m["port_doc"]):
                warns.append(f"端口 {p['host']} 未写入规范")
        cat = m["category"] or "other"
        g.update({
            "key": key, "metaKey": mkey, "registered": mkey in meta,
            "title": m["title"], "category": cat,
            "categoryLabel": seed.CATEGORY_SHORT.get(cat, cat),
            "function": m["function"] or "", "portDoc": m["port_doc"] or "",
            "repo": m["repo"], "repoKind": m["repo_kind"],
            "note": m.get("note") or "", "monitored": bool(m.get("enabled")),
            "warns": warns,
            "running": sum(1 for c in g["containers"] if c["state"] == "running"),
        })

    _cache.update(at=time.time(), raw=raw, groups=groups)
    return raw, groups


def host_kind(path: str | None) -> str | None:
    """dir / file / None — a bind mount can be either, and the UI says which."""
    if not path:
        return None
    for prefix, root in ROOTS:
        if path == prefix:
            try:
                return "dir" if root.is_dir() else None
            except OSError:
                return None
        if path.startswith(prefix + "/"):
            target = root / path[len(prefix) + 1:]
            try:
                if target.is_dir():
                    return "dir"
                if target.is_file():
                    return "file"
            except OSError:
                return None
            return None
    return None


def project_entry(conn, container_name: str) -> dict[str, Any] | None:
    """The asset entry a single container belongs to, with its compose project."""
    try:
        _, groups = _collect(conn)
    except Exception:
        return None
    for g in groups.values():
        if any(c["name"] == container_name for c in g["containers"]):
            return {
                "key": g["metaKey"], "title": g["title"], "category": g["category"],
                "categoryLabel": g["categoryLabel"], "function": g["function"],
                "repo": g["repo"], "repoKind": g["repoKind"], "note": g["note"],
                "portDoc": g["portDoc"], "monitored": g["monitored"],
                "registered": g["registered"], "warn": list(g["warns"]),
                "composeProject": g["key"], "composePath": g["composePath"],
                "workingDir": g["workingDir"],
                "containers": [c["name"] for c in g["containers"]],
            }
    return None


def assets(conn, force: bool = False) -> dict[str, Any]:
    """Per-container semantics for the container table, plus orphan projects."""
    try:
        raw, groups = _collect(conn)
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}",
                "byContainer": {}, "orphans": [], "stats": {}}

    all_meta = {r["key"]: dict(r) for r in store.all_projects(conn)}
    by_container: dict[str, dict] = {}
    warned = 0
    categorized = 0
    for g in groups.values():
        compose_path = (g["composePath"] or "").split(",")[0].strip() or None
        payload = {
            "key": g["metaKey"],
            "title": g["title"],
            "category": g["category"],
            "categoryLabel": g["categoryLabel"],
            "function": g["function"],
            "repo": g["repo"],
            "repoKind": g["repoKind"],
            "warn": g["warns"],
            "composeProject": g["key"],
            "composePath": compose_path,
            "monitored": g["monitored"],
            "registered": g["registered"],
        }
        if g["registered"]:
            categorized += len(g["containers"])
        if g["warns"]:
            warned += len(g["containers"])
        for c in g["containers"]:
            by_container[c["name"]] = payload

    seen = {g["metaKey"] for g in groups.values()}
    orphans = [
        {"key": k, "title": v["title"], "category": v["category"],
         "categoryLabel": seed.CATEGORY_SHORT.get(v["category"], v["category"]),
         "reason": "容器已卸载" if not v.get("enabled") else "无容器"}
        for k, v in sorted(all_meta.items())
        if k not in seen
    ]

    return {
        "ok": True,
        "generatedAt": _iso(int(time.time())),
        "stats": {
            "containers": len(raw),
            "projects": len(groups),
            "categorized": categorized,
            "warned": warned,
            "orphans": len(orphans),
        },
        "byContainer": by_container,
        "orphans": orphans,
    }
