"""Upstream check runner + 6h scheduler.

Gunicorn runs gevent workers and recycles them (max_requests), so the scheduler is a
thread guarded by an flock on /data: exactly one live worker owns it at a time, and the
lock is released automatically when that worker dies.
"""
from __future__ import annotations

import fcntl
import logging
import os
import threading
import time
from typing import Any

from . import github, probe, store

logger = logging.getLogger(__name__)

INTERVAL_H = float(os.environ.get("RADAR_INTERVAL_H", "6"))
FIRST_DELAY_S = float(os.environ.get("RADAR_FIRST_DELAY_S", "30"))
GAP_S = float(os.environ.get("RADAR_GAP_S", "2"))
LOCK_PATH = os.environ.get("RADAR_LOCK", "/data/radar-sched.lock")

_lock_handle = None
_started = False


def _names(p) -> list[str]:
    import json
    try:
        v = json.loads(p["containers"] or "[]")
        return v if isinstance(v, list) else []
    except ValueError:
        return []


def check_one(conn, p, with_probe: bool = True) -> dict[str, Any]:
    key = p["key"]
    names = _names(p)
    try:
        items = github.fetch_items(conn, p["repo"], p["tag_prefix"],
                                   p["strategy"] or "release")
        if not items:
            raise github.CheckError(f"没有匹配前缀 {p['tag_prefix'] or '(空)'} 的 tag")
        latest = items[0]
        refs = [i["ref"] for i in items]

        local, deploy = None, {"state": "unknown", "note": "", "image": p["image"] or ""}
        if with_probe:
            local = probe.resolve_local(p["probe"], names[0] if names else None)
            deploy = probe.deploy_state(names[0] if names else None, p["image"])
            store.set_deploy(conn, key, deploy["state"], deploy["note"])
            if deploy.get("image") and deploy["image"] != p["image"]:
                store.set_image(conn, key, deploy["image"])

        base = p["baseline_ref"]
        if local:
            store.set_local(conn, key, local["ref"], local["source"])
            if local["ref"] in refs:
                li, bi = refs.index(local["ref"]), (refs.index(base) if base in refs else len(refs))
                if li < bi:
                    # running newer than the registered baseline -> already merged upstream, move it
                    base = local["ref"]
                    store.set_baseline(conn, key, base, items[li]["published_at"])
                elif li > bi and deploy["state"] == "ok":
                    deploy = {"state": "behind",
                              "note": f"本地是 {local['ref']}，基线登记为 {base} —— 容器版本比登记更旧，确认是否回滚"}
                    store.set_deploy(conn, key, "behind", deploy["note"])

        behind = github.calc_behind(items, base)
        store.upsert_items(conn, key, items)
        store.save_run(
            conn, key, True,
            latest_ref=latest["ref"], latest_at=latest["published_at"], behind=behind,
            local_ref=local["ref"] if local else None, deploy=deploy["state"],
            summary=(latest["title"] + "｜" + latest["body"])[:github.MAX_BODY],
            url=github.compare_url(p["repo"], base, latest["ref"]),
        )
        conn.commit()
        return {"key": key, "ok": True, "latest": latest["ref"], "behind": behind,
                "local": local["ref"] if local else None, "deploy": deploy["state"]}
    except github.CheckError as e:
        store.save_run(conn, key, False, error=str(e)[:300])
        conn.commit()
        return {"key": key, "ok": False, "error": str(e)}
    except Exception as e:  # one bad repo must not kill the round
        store.save_run(conn, key, False, error=f"{type(e).__name__}: {e}"[:300])
        conn.commit()
        return {"key": key, "ok": False, "error": f"{type(e).__name__}: {e}"}


def check_all(conn, key: str | None = None) -> list[dict]:
    rows = [p for p in store.projects(conn) if not key or p["key"] == key]
    out = []
    for i, p in enumerate(rows):
        if i:
            time.sleep(GAP_S)
        out.append(check_one(conn, p))
    return out


def last_check(conn) -> str | None:
    return conn.execute("SELECT MAX(checked_at) t FROM check_run").fetchone()["t"]


def is_due(conn) -> bool:
    import datetime as dt
    t = last_check(conn)
    if not t:
        return True
    try:
        age = dt.datetime.now(store.TZ) - dt.datetime.fromisoformat(t)
    except ValueError:
        return True
    return age.total_seconds() > INTERVAL_H * 3600


def _loop() -> None:
    global _lock_handle
    os.makedirs(os.path.dirname(LOCK_PATH) or ".", exist_ok=True)
    try:
        fh = open(LOCK_PATH, "w")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _lock_handle = fh
    except OSError:
        logger.info("radar scheduler: another worker holds the lock, standing by")
        return

    time.sleep(FIRST_DELAY_S)
    while True:
        try:
            conn = store.connect()
            try:
                if is_due(conn):
                    logger.info("radar scheduler: hourly check due, running")
                    check_all(conn)
            finally:
                conn.close()
        except Exception as e:
            logger.warning(f"radar scheduler round failed: {e}")
        time.sleep(max(300.0, INTERVAL_H * 3600 / 4))


def start_scheduler() -> None:
    global _started
    if _started:
        return
    _started = True
    t = threading.Thread(target=_loop, name="radar-scheduler", daemon=True)
    t.start()
