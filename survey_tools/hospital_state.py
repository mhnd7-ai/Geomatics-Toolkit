"""Disposable page checkpoints and append-only evidence use separate SQLite files."""

import hashlib
import json
import sqlite3
import time
import zlib
from contextlib import closing, contextmanager
from pathlib import Path

from .hospital_patterns import VERSION, digest


@contextmanager
def store(folder, ledger=False):
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / ("evidence.sqlite" if ledger else "pages.sqlite")
    if root.is_symlink() or path.is_symlink():
        raise ValueError("Unsafe cache path")
    with closing(sqlite3.connect(path, timeout=5)) as db:
        db.execute("PRAGMA synchronous=FULL")
        with db:
            if ledger:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, at REAL, sha TEXT, body TEXT)"
                )
            else:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS pages(k TEXT PRIMARY KEY, touched REAL, sha TEXT, data BLOB)"
                )
        yield db


def append(folder, kind, name, body):
    if kind == "template" and (
        body.get("schema") != VERSION
        or not body.get("verification", {}).get("reviewer")
    ):
        raise ValueError("Not verified")
    with store(folder, True) as db, db:
        return db.execute(
            "INSERT INTO events(kind,name,at,sha,body) VALUES(?,?,?,?,?)",
            (kind, name, time.time(), digest(body), json.dumps(body, allow_nan=False)),
        ).lastrowid


def history(folder, kind, name):
    with store(folder, True) as db:
        for i, sha, raw in db.execute(
            "SELECT id,sha,body FROM events WHERE kind=? AND name=? ORDER BY id DESC",
            (kind, name),
        ):
            obj = json.loads(raw)
            if digest(obj) != sha:
                raise ValueError("Damaged history")
            yield i, obj


def rollback(folder, kind, name, revision):
    body = next(
        (data for i, data in history(folder, kind, name) if i == revision), None
    )
    if body is None:
        raise ValueError("Unknown revision")
    return append(folder, kind, name, body)


def usage(folder):
    with store(folder) as db:
        count, size = db.execute(
            "SELECT count(*),coalesce(sum(length(data)),0) FROM pages"
        ).fetchone()
        return {
            "entries": count,
            "compressed_bytes": size,
            "file_bytes": (Path(folder) / "pages.sqlite").stat().st_size,
        }


def checkpoint(folder, key, limit, compute, emit, check):
    if not folder or not limit:
        return compute()
    with store(folder) as db:
        hit = db.execute("SELECT sha,data FROM pages WHERE k=?", (key,)).fetchone()
        if hit:
            sha, data = hit
            if hashlib.sha256(key.encode() + data).hexdigest() == sha:
                with db:
                    db.execute(
                        "UPDATE pages SET touched=? WHERE k=?", (time.time(), key)
                    )
                emit({"event": "hit", "key": key})
                return json.loads(zlib.decompress(data))
            emit({"event": "corrupt", "key": key})
        result = compute()
        check()
        if result is None:
            return None
        data = zlib.compress(json.dumps(result, allow_nan=False).encode())
        with db:
            db.execute("BEGIN IMMEDIATE")
            if len(data) <= limit:
                db.execute(
                    "INSERT OR REPLACE INTO pages VALUES(?,?,?,?)",
                    (
                        key,
                        time.time(),
                        hashlib.sha256(key.encode() + data).hexdigest(),
                        data,
                    ),
                )
            total = db.execute(
                "SELECT coalesce(sum(length(data)),0) FROM pages"
            ).fetchone()[0]
            for k, n in db.execute(
                "SELECT k,length(data) FROM pages ORDER BY touched,k"
            ).fetchall():
                if total <= limit:
                    break
                db.execute("DELETE FROM pages WHERE k=?", (k,))
                total -= n
            check()
        emit(
            {
                "event": "stored" if len(data) <= limit else "over_budget",
                "bytes": len(data),
            }
        )
        return result


def trim(folder, limit, check=lambda: None):
    """Shared quota on regenerable page payloads, never on the review ledger."""
    if type(limit) != int or limit < 0:
        raise ValueError("Bad byte budget")
    with store(folder) as db, db:
        db.execute("BEGIN IMMEDIATE")
        total = db.execute(
            "SELECT coalesce(sum(length(data)),0) FROM pages"
        ).fetchone()[0]
        for k, n in db.execute(
            "SELECT k,length(data) FROM pages ORDER BY touched,k"
        ).fetchall():
            if total <= limit:
                break
            check()
            db.execute("DELETE FROM pages WHERE k=?", (k,))
            total -= n
    return usage(folder)
