"""GitHub release/tag fetching with ETag cache.

Monorepos publish several products under one repo (rust-srec ships `strev-v*` and
`runtime-onnx-*`), so /releases/latest is useless: pull the list and filter on
`tag_prefix` ourselves. Prereleases are skipped unless asked for.
"""
from __future__ import annotations

import os
import re
from typing import Any

import requests

from . import store

GH = "https://api.github.com"
TIMEOUT = float(os.environ.get("RADAR_HTTP_TIMEOUT", "20"))
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
MAX_BODY = 1200


class CheckError(Exception):
    pass


def _headers(etag: str | None = None) -> dict[str, str]:
    h = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "dockpeek-radar/1.0",
    }
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    if etag:
        h["If-None-Match"] = etag
    return h


def _clean(body: str | None, limit: int = MAX_BODY) -> str:
    if not body:
        return ""
    s = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    s = re.sub(r"\r", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:limit]


def _get(path: str, etag: str | None = None) -> tuple[list | dict | None, str | None]:
    try:
        r = requests.get(GH + path, headers=_headers(etag), timeout=TIMEOUT)
    except requests.Timeout:
        raise CheckError(f"GitHub 超时（>{TIMEOUT:.0f}s）")
    except requests.RequestException as e:
        raise CheckError(f"网络错误：{type(e).__name__}")

    if r.status_code == 304:
        return None, etag
    if r.status_code == 403:
        rem = r.headers.get("x-ratelimit-remaining")
        if rem == "0":
            raise CheckError("GitHub 限额耗尽（403），稍后或配 GITHUB_TOKEN")
        raise CheckError("GitHub 拒绝请求（403）")
    if r.status_code == 404:
        raise CheckError("仓库或接口不存在（404）")
    if r.status_code >= 400:
        raise CheckError(f"GitHub 返回 {r.status_code}")
    try:
        return r.json(), r.headers.get("ETag")
    except ValueError:
        raise CheckError("GitHub 返回非 JSON")


def _raw(repo: str, kind: str, conn) -> list[dict]:
    path = f"/repos/{repo}/releases?per_page=60" if kind == "release" else f"/repos/{repo}/tags?per_page=60"
    etag, cached, _ = store.cache_get(conn, f"{repo}:{kind}")
    try:
        data, new_etag = _get(path, etag)
    except CheckError:
        if cached:
            return cached
        raise
    if data is None:
        return cached or []
    if not isinstance(data, list):
        raise CheckError(f"{kind} 返回格式异常")
    store.cache_put(conn, f"{repo}:{kind}", new_etag, data)
    return data


def fetch_items(conn, repo: str, prefix: str, strategy: str = "release",
                include_pre: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if strategy != "tags":
        for r in _raw(repo, "release", conn):
            tag = r.get("tag_name") or ""
            if not tag or r.get("draft"):
                continue
            if r.get("prerelease") and not include_pre:
                continue
            if prefix and not tag.startswith(prefix):
                continue
            out.append({
                "ref": tag,
                "kind": "release",
                "title": (r.get("name") or tag).strip(),
                "body": _clean(r.get("body")),
                "published_at": r.get("published_at") or r.get("created_at") or "",
                "url": r.get("html_url") or "",
            })
    if not out:
        for t in _raw(repo, "tags", conn):
            tag = t.get("name") or ""
            if not tag or (prefix and not tag.startswith(prefix)):
                continue
            out.append({
                "ref": tag, "kind": "tag", "title": tag, "body": "",
                "published_at": "", "url": f"https://github.com/{repo}/releases/tag/{tag}",
            })
    out.sort(key=lambda x: x["published_at"], reverse=True)
    return out


def calc_behind(items: list[dict], baseline_ref: str | None) -> int | None:
    """How many releases sit above the merged baseline (baseline itself not counted)."""
    if not items:
        return None
    refs = [i["ref"] for i in items]
    if baseline_ref and baseline_ref in refs:
        return refs.index(baseline_ref)
    return None


def compare_url(repo: str, base: str | None, latest: str | None) -> str:
    if base and latest and base != latest:
        return f"https://github.com/{repo}/compare/{base}...{latest}"
    return f"https://github.com/{repo}/releases"


def rate_limit() -> dict[str, Any]:
    try:
        r = requests.get(GH + "/rate_limit", headers=_headers(), timeout=8)
        core = (r.json().get("resources") or {}).get("core") or {}
        return {"limit": core.get("limit"), "remaining": core.get("remaining"),
                "reset": core.get("reset"), "authenticated": bool(TOKEN)}
    except Exception:
        return {"limit": None, "remaining": None, "reset": None, "authenticated": bool(TOKEN)}
