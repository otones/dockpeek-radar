"""Local version probe + deploy drift detection.

local: what upstream version is actually running here (file / exec / image tag).
deploy: container ImageID vs the ImageID the same tag points to now -> `stale` means
someone built but forgot `up -d`, the quietest failure mode on this host.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TZ = timezone(timedelta(hours=8))
HOST_ROOT = Path(os.environ.get("HOST_DOCKER_ROOT", "/host/docker"))
TIMEOUT = float(os.environ.get("RADAR_DOCKER_TIMEOUT", "10"))

_client = None


def client():
    global _client
    if _client is None:
        import docker
        _client = docker.from_env(timeout=TIMEOUT)
    return _client


def fmt_ts(s: str | None) -> str:
    if not s:
        return "—"
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TZ).strftime("%m-%d %H:%M")
    except ValueError:
        return s[:16]


def inspect_container(name: str) -> dict | None:
    try:
        c = client().containers.get(name)
    except Exception:
        return None
    attrs = c.attrs
    state = attrs.get("State") or {}
    return {
        "name": name,
        "image_id": attrs.get("Image"),
        "config_image": (attrs.get("Config") or {}).get("Image"),
        "created": attrs.get("Created") or "",
        "started": state.get("StartedAt") or "",
        "running": bool(state.get("Running")),
        "health": (state.get("Health") or {}).get("Status"),
        "status": state.get("Status"),
    }


def inspect_image(ref: str) -> dict | None:
    try:
        img = client().images.get(ref)
    except Exception:
        return None
    return {"id": img.id, "created": img.attrs.get("Created") or ""}


def exec_out(container: str, cmd: list[str]) -> str | None:
    try:
        res = client().containers.get(container).exec_run(cmd, tty=True, demux=False)
        out = res.output or b""
        return out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out)
    except Exception:
        return None


def _match(pattern: str, text: str) -> str | None:
    try:
        m = re.search(pattern, text, flags=re.M)
    except re.error:
        return None
    if not m:
        return None
    return m.group(1) if m.groups() else m.group(0)


def resolve_local(spec: str | None, container: str | None = None) -> dict | None:
    if not spec:
        return None
    try:
        s = json.loads(spec)
    except ValueError:
        return None
    kind = s.get("type")
    prefix = s.get("prefix", "")
    raw = None
    source = ""

    if kind == "file":
        try:
            text = (HOST_ROOT / s["path"]).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        raw = _match(s["pattern"], text)
        source = s["path"]
    elif kind == "exec":
        out = exec_out(s["container"], s["cmd"])
        if not out:
            return None
        raw = _match(s["pattern"], out)
        source = f"{s['container']} · {' '.join(s['cmd'])[:40]}"
    elif kind == "image_tag":
        name = s.get("container") or container
        ct = inspect_container(name) if name else None
        if not ct or not ct.get("config_image"):
            return None
        raw = _match(s["pattern"], ct["config_image"])
        source = f"容器镜像 {ct['config_image']}"
    if not raw:
        return None
    return {"ref": prefix + raw, "source": source}


def deploy_state(container: str | None, image: str | None) -> dict:
    if not container:
        return {"state": "unknown", "note": "", "image": image or ""}
    ct = inspect_container(container)
    if ct is None:
        return {"state": "unknown", "note": "读不到容器（socket 未挂载或容器不存在）", "image": image or ""}
    tag = ct.get("config_image") or image or ""
    img = inspect_image(tag) if tag else None
    if img is None:
        return {"state": "unknown", "note": f"读不到镜像 {tag}", "image": tag}
    if ct["image_id"] == img["id"]:
        return {"state": "ok", "note": "", "image": tag}
    return {
        "state": "stale",
        "note": (f"{tag} 已更新到 {fmt_ts(img['created'])} 的构建，但容器还在跑 "
                 f"{fmt_ts(ct['created'])} 的旧镜像 —— build 了没重建容器，"
                 f"要 `docker compose up -d --force-recreate`"),
        "image": tag,
    }


def container_facts(name: str) -> dict | None:
    """Raw facts for the container detail: mounts, network, restart, labels.

    Env values are never returned — only their count. A detail page is not a
    place to leak passwords to a browser.
    """
    try:
        a = client().containers.get(name).attrs
    except Exception:
        return None
    cfg = a.get("Config") or {}
    hc = a.get("HostConfig") or {}
    st = a.get("State") or {}
    ns = a.get("NetworkSettings") or {}

    mounts = []
    for m in a.get("Mounts") or []:
        rw = m.get("RW")
        mounts.append({
            "type": m.get("Type") or "bind",
            "name": m.get("Name") or "",
            "source": m.get("Source") or "",
            "dest": m.get("Destination") or "",
            "mode": m.get("Mode") or ("rw" if rw is not False else "ro"),
            "rw": rw is not False,
        })
    mounts.sort(key=lambda m: m["dest"])

    ports = []
    seen_ports: dict[tuple[str, str], dict] = {}
    for cp, binds in (ns.get("Ports") or {}).items():
        if not binds:
            ports.append({"container": cp, "host": "", "ip": ""})
            continue
        for b in binds:
            # the same publish shows up once per bind address (0.0.0.0 and ::)
            host = b.get("HostPort") or ""
            item = seen_ports.setdefault((cp, host), {"container": cp, "host": host, "ips": []})
            ip = b.get("HostIp") or "0.0.0.0"
            if ip not in item["ips"]:
                item["ips"].append(ip)
    for item in seen_ports.values():
        wildcard = any(i in ("0.0.0.0", "::", "") for i in item["ips"])
        item["ip"] = "" if wildcard else ", ".join(item["ips"])
        ports.append(item)
    ports.sort(key=lambda p: int(p["host"]) if p["host"].isdigit() else 99999)

    networks = [{"name": n, "ip": (c or {}).get("IPAddress") or ""}
                for n, c in (ns.get("Networks") or {}).items()]

    image_id = a.get("Image") or ""
    return {
        "name": name,
        "id": (a.get("Id") or "")[:12],
        "image": cfg.get("Image") or "",
        "imageId": image_id.split(":")[-1][:12],
        "state": st.get("Status") or "",
        "running": bool(st.get("Running")),
        "health": (st.get("Health") or {}).get("Status") or "",
        "created": a.get("Created") or "",
        "started": st.get("StartedAt") or "",
        "finished": st.get("FinishedAt") or "",
        "exitCode": st.get("ExitCode"),
        "restart": (hc.get("RestartPolicy") or {}).get("Name") or "no",
        "networkMode": hc.get("NetworkMode") or "",
        "privileged": bool(hc.get("Privileged")),
        "ports": ports,
        "networks": networks,
        "mounts": mounts,
        "labels": cfg.get("Labels") or {},
        "envCount": len(cfg.get("Env") or []),
    }


def containers_state(names: list[str]) -> list[dict[str, Any]]:
    out = []
    for n in names:
        ct = inspect_container(n)
        out.append({
            "name": n,
            "running": bool(ct and ct["running"]),
            "state": (ct or {}).get("status") or "missing",
            "health": (ct or {}).get("health") or "none",
            "image": (ct or {}).get("config_image") or "",
        })
    return out
