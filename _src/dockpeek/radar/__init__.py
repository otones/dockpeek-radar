"""Upstream radar blueprint: mounted on dockpeek at /radar/api/*.

Everything a browser needs comes from here; nothing here touches dockpeek's own
container endpoints. The two kinds of "update" stay separate on purpose:
  /check-updates  -> image digest newer  -> rebuild the container
  /radar/api/check -> upstream release   -> re-apply the fork patches
"""
from __future__ import annotations

import os
import time
from functools import wraps
from typing import Any

from flask import Blueprint, jsonify, request, current_app

from . import checker, github, inventory, probe, seed, store

bp = Blueprint("radar", __name__, url_prefix="/radar/api")

_rl_cache: dict[str, Any] = {"at": 0.0, "data": None}


def login_required(f):
    @wraps(f)
    def wrapped(*a, **kw):
        if current_app.config.get("DISABLE_AUTH"):
            return f(*a, **kw)
        from flask_login import current_user
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        return f(*a, **kw)
    return wrapped


def _conn():
    return store.connect()


def _live(names: list[str]) -> dict[str, Any]:
    states = probe.containers_state(names)
    return {
        "running": sum(1 for s in states if s["running"]),
        "total": len(states),
        "containers": states,
    }


def _project_payload(p) -> dict[str, Any]:
    d = store.public(p)
    d["live"] = _live(d["containers"])
    return d


def rate_limit() -> dict[str, Any]:
    if _rl_cache["data"] and time.time() - _rl_cache["at"] < 60:
        return _rl_cache["data"]
    data = github.rate_limit()
    _rl_cache.update(at=time.time(), data=data)
    return data


@bp.get("/projects")
@login_required
def list_projects():
    conn = _conn()
    try:
        rows = store.projects(conn)
        data = [_project_payload(p) for p in rows]
        return jsonify({"ok": True, "projects": data, **store.counts(conn), "rate": rate_limit()})
    finally:
        conn.close()


@bp.get("/projects/<key>")
@login_required
def project_detail(key: str):
    conn = _conn()
    try:
        p = store.get(conn, key)
        if p is None:
            return jsonify({"ok": False, "error": "unknown project"}), 404
        d = _project_payload(p)
        rows = store.items(conn, key)
        refs = [r["ref"] for r in rows]
        base = p["baseline_ref"]
        base_i = refs.index(base) if base in refs else -1
        d["items"] = [
            {"ref": r["ref"], "kind": r["kind"], "title": r["title"], "body": r["body"],
             "at": (r["published_at"] or "")[:10], "url": r["url"],
             "fresh": (i < base_i) if base_i >= 0 else (i == 0 and r["ref"] != base)}
            for i, r in enumerate(rows)
        ]
        return jsonify({"ok": True, "project": d})
    finally:
        conn.close()


@bp.post("/check")
@login_required
def run_check():
    body = request.get_json(silent=True) or {}
    scope = (body.get("scope") or "all").strip()
    key = None if scope in ("all", "") else scope
    conn = _conn()
    try:
        results = checker.check_all(conn, key)
        return jsonify({"ok": True, "results": results,
                        "projects": [_project_payload(p) for p in store.projects(conn)],
                        **store.counts(conn), "rate": rate_limit()})
    finally:
        conn.close()


@bp.post("/projects/<key>/baseline")
@login_required
def set_baseline(key: str):
    body = request.get_json(silent=True) or {}
    conn = _conn()
    try:
        p = store.get(conn, key)
        if p is None:
            return jsonify({"ok": False, "error": "unknown project"}), 404
        ref = (body.get("ref") or p["latest_ref"] or p["local_ref"] or "").strip()
        if not ref:
            return jsonify({"ok": False, "error": "还没有最新版本号，先检查一次"}), 400
        at = None
        for it in store.items(conn, key):
            if it["ref"] == ref:
                at = it["published_at"]
                break
        store.set_baseline(conn, key, ref, at)
        conn.commit()
        checker.check_all(conn, key)  # recompute behind against the new baseline
        return jsonify({"ok": True, "project": _project_payload(store.get(conn, key))})
    finally:
        conn.close()


@bp.post("/projects/<key>/ignore")
@login_required
def set_ignore(key: str):
    body = request.get_json(silent=True) or {}
    conn = _conn()
    try:
        if store.get(conn, key) is None:
            return jsonify({"ok": False, "error": "unknown project"}), 404
        ref = (body.get("ref") or "").strip() or None
        store.set_ignore(conn, key, ref)
        conn.commit()
        return jsonify({"ok": True, "project": _project_payload(store.get(conn, key))})
    finally:
        conn.close()


@bp.get("/assets")
@login_required
def asset_index():
    conn = _conn()
    try:
        return jsonify(inventory.assets(conn, force=request.args.get("force") == "1"))
    finally:
        conn.close()


@bp.get("/containers/<name>")
@login_required
def container_detail(name: str):
    """One container, one page: mounts / ports / GitHub / compose / upstream.

    Facts come from the daemon; semantics come from the same ledger the table
    uses, so the detail can never disagree with the row it was opened from.
    """
    facts = probe.container_facts(name)
    if facts is None:
        return jsonify({"ok": False, "error": "读不到该容器（不存在，或 docker.sock 未挂载）"}), 404

    project = None
    conn = _conn()
    try:
        entry = inventory.project_entry(conn, name)
        if entry:
            row = store.get(conn, entry["key"]) if entry["registered"] else None
            pj = store.public(row) if row else None
            repo = entry["repo"] or ""
            compose = (entry["composePath"] or "").split(",")[0].strip()
            project = {
                "key": entry["key"], "title": entry["title"],
                "category": entry["category"], "categoryLabel": entry["categoryLabel"],
                "function": entry["function"],
                "repo": repo, "repoUrl": f"https://github.com/{repo}" if repo else "",
                "repoKind": entry["repoKind"],
                "kindLabel": seed.KIND_LABEL.get(entry["repoKind"], entry["repoKind"] or "未登记"),
                "note": entry["note"], "portDoc": entry["portDoc"],
                "monitored": entry["monitored"], "registered": entry["registered"],
                "warn": entry["warn"],
                "composeProject": entry["composeProject"], "composePath": compose,
                "composeExists": inventory.host_exists(compose or None),
                "workingDir": entry["workingDir"] or "",
                "containers": entry["containers"],
                "upstream": {
                    "latest": pj["latest"]["ref"], "behind": pj["behind"],
                    "checkedAt": pj["check"]["at"], "baseline": pj["baseline"]["ref"],
                    "url": pj["check"]["url"], "status": pj["status"],
                } if pj else None,
                "deploy": pj["deploy"] if pj else None,
            }
    finally:
        conn.close()

    for m in facts["mounts"]:
        if m["type"] == "bind":
            m["exists"] = inventory.host_exists(m["source"])
            m["kind"] = inventory.host_kind(m["source"])
        else:
            m["exists"] = None
            m["kind"] = None

    return jsonify({"ok": True, "container": facts, "project": project})


@bp.get("/meta")
@login_required
def meta():
    return jsonify({"ok": True, "categories": [
        {"key": k, "label": l, "short": seed.CATEGORY_SHORT.get(k, l), "range": r}
        for k, l, r in seed.CATEGORIES
    ], "kinds": seed.KIND_LABEL})


def init_app(app) -> None:
    store.init(seed.loader)
    app.register_blueprint(bp)
    checker.start_scheduler()
