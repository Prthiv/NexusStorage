"""SQLite storage: scan sessions, file index, settings, plans, action journal."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

APP_NAME = "NexusStorage"


def app_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    p = Path(base) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


APP_DIR = app_dir()
DB_PATH = APP_DIR / "nexus.db"
JOURNAL_PATH = APP_DIR / "actions.jsonl"
QUARANTINE_DIR = APP_DIR / "quarantine"
LOG_PATH = APP_DIR / "app.log"

SCHEMA = """
CREATE TABLE IF NOT EXISTS session (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    started   REAL NOT NULL,
    finished  REAL,
    status    TEXT DEFAULT 'running',
    roots     TEXT,
    files     INTEGER DEFAULT 0,
    logical   INTEGER DEFAULT 0,
    allocated INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS file (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    session  INTEGER NOT NULL,
    path     TEXT NOT NULL,
    root     TEXT,
    dir      TEXT,
    bucket   TEXT,
    name     TEXT,
    ext      TEXT,
    size     INTEGER,
    alloc    INTEGER,
    dev      INTEGER,
    ino      INTEGER,
    nlink    INTEGER,
    mtime    REAL,
    atime    REAL
);
CREATE INDEX IF NOT EXISTS ix_file_session ON file(session);
CREATE INDEX IF NOT EXISTS ix_file_alloc   ON file(session, alloc DESC);
CREATE INDEX IF NOT EXISTS ix_file_bucket  ON file(session, bucket);
CREATE INDEX IF NOT EXISTS ix_file_dir     ON file(session, dir);
CREATE INDEX IF NOT EXISTS ix_file_ext     ON file(session, ext);
CREATE TABLE IF NOT EXISTS setting (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS plan (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    created REAL NOT NULL,
    payload TEXT,
    status  TEXT DEFAULT 'draft',
    freed   INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS action (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    plan   INTEGER,
    ts     REAL,
    op     TEXT,
    path   TEXT,
    size   INTEGER,
    ok     INTEGER,
    error  TEXT
);
"""


class Store:
    """Single connection guarded by a lock - worker thread inserts, UI reads."""

    def __init__(self, path: str | os.PathLike | None = None) -> None:
        self.path = str(path or DB_PATH)
        self._lock = threading.RLock()
        self._con = sqlite3.connect(self.path, timeout=60, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA synchronous=NORMAL")
        self._con.executescript(SCHEMA)
        self._con.commit()

    # ---------------------------------------------------------------- helpers
    def close(self) -> None:
        with self._lock:
            try:
                self._con.close()
            except Exception:
                pass

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._con.execute(sql, tuple(params))
            self._con.commit()
            return cur

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._con.execute(sql, tuple(params)))

    def one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # --------------------------------------------------------------- settings
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.one("SELECT value FROM setting WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO setting(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def get_json(self, key: str, default: Any = None) -> Any:
        raw = self.get_setting(key, "")
        if not raw:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def set_json(self, key: str, value: Any) -> None:
        self.set_setting(key, json.dumps(value))

    # --------------------------------------------------------------- sessions
    def new_session(self, roots: list[str]) -> int:
        cur = self.execute(
            "INSERT INTO session(started,status,roots) VALUES(?,?,?)",
            (time.time(), "running", json.dumps(roots)),
        )
        return int(cur.lastrowid)

    def add_files(self, session: int, rows: list[tuple]) -> None:
        sql = (
            "INSERT INTO file(session,path,root,dir,bucket,name,ext,size,alloc,"
            "dev,ino,nlink,mtime,atime) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
        )
        with self._lock:
            self._con.executemany(sql, rows)
            self._con.commit()

    def finish_session(self, session: int, status: str = "done") -> None:
        stats = self.one(
            "SELECT COUNT(*) c, COALESCE(SUM(size),0) s, COALESCE(SUM(alloc),0) a "
            "FROM file WHERE session=?",
            (session,),
        )
        self.execute(
            "UPDATE session SET finished=?,status=?,files=?,logical=?,allocated=? WHERE id=?",
            (time.time(), status, stats["c"], stats["s"], stats["a"], session),
        )

    def latest_session(self, status: str = "done") -> sqlite3.Row | None:
        return self.one(
            "SELECT * FROM session WHERE status=? ORDER BY id DESC LIMIT 1", (status,)
        )

    def session_stats(self, session: int) -> dict[str, Any]:
        row = self.one("SELECT * FROM session WHERE id=?", (session,))
        return dict(row) if row else {}

    # ---------------------------------------------------------------- queries
    def top_buckets(self, session: int, limit: int = 40) -> list[dict[str, Any]]:
        rows = self.query(
            "SELECT bucket, SUM(alloc) a, SUM(size) s, COUNT(*) c FROM file "
            "WHERE session=? AND bucket IS NOT NULL GROUP BY bucket "
            "ORDER BY a DESC LIMIT ?",
            (session, limit),
        )
        return [dict(r) for r in rows]

    def bucket_children(self, session: int, parent: str) -> list[dict[str, Any]]:
        prefix = parent.rstrip("\\") + "\\"
        rows = self.query(
            "SELECT bucket, SUM(alloc) a, COUNT(*) c FROM file "
            "WHERE session=? AND bucket LIKE ? GROUP BY bucket ORDER BY a DESC LIMIT 200",
            (session, prefix + "%"),
        )
        return [dict(r) for r in rows]

    def big_files(
        self, session: int, limit: int = 200, min_bytes: int = 50 * 1024 * 1024,
        search: str = "",
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT path,name,size,alloc,mtime,atime,ext,nlink FROM file "
            "WHERE session=? AND alloc>=?"
        )
        params: list[Any] = [session, min_bytes]
        if search:
            sql += " AND path LIKE ?"
            params.append(f"%{search}%")
        sql += " ORDER BY alloc DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self.query(sql, params)]

    def ext_breakdown(self, session: int, limit: int = 18) -> list[dict[str, Any]]:
        rows = self.query(
            "SELECT ext, SUM(alloc) a, COUNT(*) c FROM file WHERE session=? "
            "GROUP BY ext ORDER BY a DESC LIMIT ?",
            (session, limit),
        )
        return [dict(r) for r in rows]

    def path_stats(self, session: int, path: str) -> dict[str, int]:
        """Unique (inode-deduped) bytes owned by a path prefix."""
        p = path.rstrip("\\")
        row = self.one(
            "SELECT COALESCE(SUM(m),0) a FROM ("
            "  SELECT MAX(alloc) m FROM file WHERE session=? AND (dir=? OR dir LIKE ?) "
            "  GROUP BY dev, ino)",
            (session, p, p + "\\%"),
        )
        return {"alloc": int(row["a"]) if row else 0}

    def dir_children(self, session: int, parent: str, limit: int = 300) -> list[dict[str, Any]]:
        p = parent.rstrip("\\")
        rows = self.query(
            "SELECT dir, SUM(alloc) a, COUNT(*) c FROM file WHERE session=? AND (dir=? OR dir LIKE ?) "
            "GROUP BY dir ORDER BY a DESC LIMIT ?",
            (session, p, p + "\\%", limit),
        )
        return [dict(r) for r in rows]

    # ----------------------------------------------------------------- action
    def log_action(self, plan: int | None, op: str, path: str, size: int,
                   ok: bool, error: str = "") -> None:
        self.execute(
            "INSERT INTO action(plan,ts,op,path,size,ok,error) VALUES(?,?,?,?,?,?,?)",
            (plan, time.time(), op, path, size, 1 if ok else 0, error),
        )
        try:
            with open(JOURNAL_PATH, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({
                    "ts": time.time(), "plan": plan, "op": op,
                    "path": path, "bytes": size, "ok": ok, "error": error,
                }) + "\n")
        except Exception:
            pass

    def recent_actions(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM action ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

