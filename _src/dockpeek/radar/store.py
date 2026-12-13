"""radar store: SQLite for upstream project state.

Two kinds of fields, deliberately kept apart:
  * content  (title/repo/category/risk/touched_files/steps/probe ...) -> overwritten from seed.py on every boot
  * state    (baseline_ref/at, ignore_ref)                            -> never touched by seed sync
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

TZ = timezone(timedelta(hours=8))
DB_PATH = os.environ.get("RADAR_DB", "/data/radar.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
  key           TEXT PRIMARY KEY,
  title         TEXT NOT NULL,
  repo          TEXT NOT NULL,
  repo_kind     TEXT NOT NULL DEFAULT 'upstream',
  image         TEXT,
  tag_prefix    TEXT NOT NULL DEFAULT '',
  strategy      TEXT NOT NULL DEFAULT 'release',
  category      TEXT NOT NULL DEFAULT 'other',
  function      TEXT,
  note          TEXT,
  port_doc      TEXT,
  compose_path  TEXT,
  containers    TEXT,
  baseline_ref  TEXT,
  baseline_at   TEXT,
  baseline_note TEXT,
  ignore_ref    TEXT,
  risk          TEXT NOT NULL DEFAULT 'mirror',
  risk_label    TEXT,
  risk_note     TEXT,
  probe         TEXT,
  touched_files TEXT,
  steps         TEXT,
  local_ref     TEXT,
  local_at      TEXT,
  local_source  TEXT,
  deploy_state  TEXT,
  deploy_note   TEXT,
  checked_at    TEXT,
  latest_ref    TEXT,
  latest_at     TEXT,
  behind        INTEGER,
  summary       TEXT,
  error         TEXT,
  url           TEXT,
  enabled       INTEGER NOT NULL DEFAULT 1,
  updated_at    TEXT
);

CREATE TABLE IF NOT EXISTS release_cache (
  repo       TEXT PRIMARY KEY,
  etag       TEXT,
  fetched_at TEXT,
  payload    TEXT
);

CREATE TABLE IF NOT EXISTS check_run (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  project_key TEXT NOT NULL,
  checked_at  TEXT NOT NULL,
  ok          INTEGER NOT NULL,
  latest_ref  TEXT,
  latest_at   TEXT,
  behind      INTEGER,
  local_ref   TEXT,
  deploy      TEXT,
  summary     TEXT,
  url         TEXT,
  error       TEXT
);
CREATE INDEX IF NOT EXISTS idx_run_key ON check_run(project_key, id DESC);

CREATE TABLE IF NOT EXISTS upstream_item (
  project_key  TEXT NOT NULL,
  ref          TEXT NOT NULL,
  kind         TEXT,
  title        TEXT,
  body         TEXT,
  published_at TEXT,
  url          TEXT,
  seen_at      TEXT,
  PRIMARY KEY (project_key, ref)
);
"""

CONTENT = (
    "title", "repo", "repo_kind", "image", "tag_prefix", "strategy", "category",
    "function", "note", "port_doc", "compose_path", "containers", "baseline_note",
    "risk", "risk_label", "risk_note", "probe", "touched_files", "steps", "enabled",
)


def now_iso() -> str:
    return datetime.now(TZ).replace(microsecond=0).isoformat()


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _norm(seed: dict[str, Any]) -> dict[str, Any]:
    """JSON-ish columns are stored as text; containers as comma list -> json."""
    row = dict(seed)
    for k in ("containers", "touched_files", "steps"):
        v = row.get(k)
        if isinstance(v, (list, tuple)):
            row[k] = json.dumps(list(v), ensure_ascii=False) if k == "containers" else "\n".join(v)
    for k in ("probe",):
        v = row.get(k)
        if isinstance(v, dict):
            row[k] = json.dumps(v, ensure_ascii=False)
    row.setdefault("enabled", 1)
    return row


def init(seed_loader=None) -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        if seed_loader:
            ts = now_iso()
            for raw in seed_loader():
                p = _norm(raw)
                keys = [c for c in CONTENT if c in p]
                existing = conn.execute("SELECT key FROM project WHERE key = ?", (p["key"],)).fetchone()
                if existing is None:
                    cols = ["key", *keys, "baseline_ref", "baseline_at", "updated_at"]
                    conn.execute(
                        f"INSERT INTO project ({','.join(cols)}) VALUES ({','.join(':' + c for c in cols)})",
                        {**{c: p.get(c) for c in keys}, "key": p["key"],
                         "baseline_ref": p.get("baseline_ref"), "baseline_at": p.get("baseline_at"),
                         "updated_at": ts},
                    )
                else:
                    sets = ", ".join(f"{c} = :{c}" for c in keys)
                    conn.execute(
                        f"UPDATE project SET {sets}, updated_at = :ts WHERE key = :key",
                        {**{c: p.get(c) for c in keys}, "key": p["key"], "ts": ts},
                    )
                    # first boot after a schema/seed change: give it the seed baseline once,
                    # never overwrite a baseline the user already moved
                    if p.get("baseline_ref"):
                        conn.execute(
                            "UPDATE project SET baseline_ref = ?, baseline_at = ? "
                            "WHERE key = ? AND baseline_ref IS NULL",
                            (p["baseline_ref"], p.get("baseline_at"), p["key"]),
                        )
            conn.commit()
    finally:
        conn.close()


def projects(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM project WHERE enabled = 1 ORDER BY category, key").fetchall()


def all_projects(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM project ORDER BY category, key").fetchall()


def get(conn: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM project WHERE key = ?", (key,)).fetchone()


def cache_get(conn: sqlite3.Connection, repo: str) -> tuple[str | None, list | None, str | None]:
    r = conn.execute("SELECT * FROM release_cache WHERE repo = ?", (repo,)).fetchone()
    if not r:
        return None, None, None
    try:
        return r["etag"], json.loads(r["payload"] or "[]"), r["fetched_at"]
    except ValueError:
        return r["etag"], None, r["fetched_at"]


def cache_put(conn: sqlite3.Connection, repo: str, etag: str | None, payload: list) -> None:
    conn.execute(
        """INSERT INTO release_cache (repo, etag, fetched_at, payload) VALUES (?,?,?,?)
           ON CONFLICT(repo) DO UPDATE SET etag=excluded.etag, fetched_at=excluded.fetched_at,
             payload=excluded.payload""",
        (repo, etag, now_iso(), json.dumps(payload, ensure_ascii=False)),
    )


def save_run(conn: sqlite3.Connection, key: str, ok: bool, **kw: Any) -> None:
    conn.execute(
        """INSERT INTO check_run
           (project_key, checked_at, ok, latest_ref, latest_at, behind, local_ref, deploy, summary, url, error)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (key, now_iso(), 1 if ok else 0, kw.get("latest_ref"), kw.get("latest_at"),
         kw.get("behind"), kw.get("local_ref"), kw.get("deploy"), kw.get("summary"),
         kw.get("url"), kw.get("error")),
    )
    if ok:
        conn.execute(
            """UPDATE project SET checked_at=?, latest_ref=?, latest_at=?, behind=?, summary=?,
                 url=?, error=NULL WHERE key=?""",
            (now_iso(), kw.get("latest_ref"), kw.get("latest_at"), kw.get("behind"),
             kw.get("summary"), kw.get("url"), key),
        )
    else:
        conn.execute(
            "UPDATE project SET checked_at=?, error=? WHERE key=?",
            (now_iso(), kw.get("error"), key),
        )


def set_local(conn, key: str, ref: str, source: str) -> None:
    conn.execute("UPDATE project SET local_ref=?, local_source=?, local_at=? WHERE key=?",
                 (ref, source, now_iso(), key))


def set_deploy(conn, key: str, state: str, note: str) -> None:
    conn.execute("UPDATE project SET deploy_state=?, deploy_note=? WHERE key=?", (state, note, key))


def set_image(conn, key: str, image: str) -> None:
    conn.execute("UPDATE project SET image=? WHERE key=?", (image, key))


def set_baseline(conn, key: str, ref: str, at: str | None) -> None:
    conn.execute(
        "UPDATE project SET baseline_ref=?, baseline_at=COALESCE(?, baseline_at), ignore_ref=NULL, "
        "updated_at=? WHERE key=?",
        (ref, at, now_iso(), key),
    )


def set_ignore(conn, key: str, ref: str | None) -> None:
    conn.execute("UPDATE project SET ignore_ref=?, updated_at=? WHERE key=?", (ref, now_iso(), key))


def upsert_items(conn, key: str, items: list[dict]) -> None:
    ts = now_iso()
    for it in items[:30]:
        conn.execute(
            """INSERT INTO upstream_item (project_key, ref, kind, title, body, published_at, url, seen_at)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(project_key, ref) DO UPDATE SET title=excluded.title, body=excluded.body,
                 published_at=excluded.published_at, url=excluded.url, seen_at=excluded.seen_at""",
            (key, it["ref"], it.get("kind", "release"), it.get("title"), it.get("body"),
             it.get("published_at"), it.get("url"), ts),
        )


def items(conn, key: str, limit: int = 8) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM upstream_item WHERE project_key=? ORDER BY published_at DESC, ref DESC LIMIT ?",
        (key, limit),
    ).fetchall()


def status_of(p: sqlite3.Row, stale_after_h: float = 7) -> str:
    if p["error"]:
        return "error"
    if not p["checked_at"]:
        return "stale"
    latest = p["latest_ref"]
    if latest and latest in (p["baseline_ref"], p["ignore_ref"]):
        return "current"
    if p["behind"] is not None and p["behind"] > 0:
        return "updated"
    return "current"


def public(p: sqlite3.Row) -> dict[str, Any]:
    try:
        containers = json.loads(p["containers"] or "[]")
    except ValueError:
        containers = []
    return {
        "key": p["key"],
        "title": p["title"],
        "repo": p["repo"],
        "repoKind": p["repo_kind"],
        "image": p["image"],
        "tagPrefix": p["tag_prefix"],
        "strategy": p["strategy"],
        "category": p["category"],
        "function": p["function"] or "",
        "portDoc": p["port_doc"] or "",
        "composePath": p["compose_path"] or "",
        "containers": containers,
        "status": status_of(p),
        "behind": p["behind"],
        "baseline": {"ref": p["baseline_ref"], "at": p["baseline_at"]},
        "latest": {"ref": p["latest_ref"], "at": p["latest_at"]},
        "local": {"ref": p["local_ref"], "source": p["local_source"]},
        "deploy": {"state": p["deploy_state"] or "unknown", "note": p["deploy_note"] or ""},
        "risk": {"code": p["risk"], "label": p["risk_label"] or p["risk"], "note": p["risk_note"] or ""},
        "check": {
            "at": p["checked_at"],
            "error": p["error"],
            "summary": p["summary"],
            "url": p["url"] or f"https://github.com/{p['repo']}/releases",
        },
        "changed": (p["touched_files"] or "").splitlines(),
        "steps": (p["steps"] or "").splitlines(),
        "baselineNote": p["baseline_note"] or "",
        "ignoreRef": p["ignore_ref"],
    }


def counts(conn) -> dict[str, Any]:
    rows = projects(conn)
    c = {"updated": 0, "current": 0, "error": 0, "stale": 0}
    for r in rows:
        c[status_of(r)] = c.get(status_of(r), 0) + 1
    last = conn.execute("SELECT MAX(checked_at) t FROM check_run").fetchone()["t"]
    return {"counts": c, "total": len(rows), "lastCheck": last}
