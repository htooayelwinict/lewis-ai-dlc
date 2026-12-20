"""One short, checksummed journal per behavior. No implicit initialization."""

import hashlib
import json
import os
import re
import sqlite3
import stat
import time
import uuid
from contextlib import closing, contextmanager
from pathlib import Path


class Refused(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,99}", value),
            "use a stable lowercase ID (letters, digits, dot, underscore, hyphen)")
    return value


def key(project, behavior):
    parts = project.split("/")
    require(len(parts) <= 2, "expected project or org/project")
    return "/".join(map(identifier, parts)), identifier(behavior)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def location(path):
    require(path and Path(path).is_absolute(), "set DLC_STATE or --state to the runner's absolute path")
    root = Path(path)
    require(root.resolve() == root and not any((p / ".git").exists() for p in (root, *root.parents)),
            "state must be a real directory outside all worktrees")
    return root


def private(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077
            and info.st_mode & 0o600 == 0o600 and (directory or info.st_nlink == 1),
            f"unsafe or unreadable state at {path}")


def init(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    with closing(sqlite3.connect(root / "ledger.db")) as db:
        db.executescript("""
            PRAGMA user_version = 13;
            CREATE TABLE cases (
                project TEXT, behavior TEXT, version TEXT NOT NULL, body BLOB NOT NULL,
                PRIMARY KEY(project, behavior)
            ) WITHOUT ROWID;
            CREATE TABLE claims (attempt TEXT PRIMARY KEY, patch TEXT NOT NULL);
        """)


@contextmanager
def database(root, write=False):
    private(root, True)
    path = root / "ledger.db"
    private(path)
    mode = "rw" if write else "ro"
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True,
                                 timeout=1, isolation_level=None)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        require(db.execute("PRAGMA user_version").fetchone() == (13,), "unknown ledger version")
        yield db
        db.commit()


def read(db, pair, expected=None):
    row = db.execute("SELECT version,body FROM cases WHERE project=? AND behavior=?", pair).fetchone()
    require(row is not None, "unknown behavior on this runner; check the project and behavior IDs")
    version, body = row
    require(digest(body) == version, "damaged behavior record; reconcile the authoritative store")
    record = json.loads(body)
    require((record["project"], record["behavior"]) == pair and record["events"],
            "invalid behavior record")
    require(expected is None or expected == version, "stale version; read status and history")
    return version, record


def save(db, record, event, **details):
    record["events"].append(dict(event=event, time_ns=time.time_ns(), **details))
    body = encode(record)
    version = digest(body)
    db.execute("""INSERT INTO cases VALUES (?,?,?,?)
                  ON CONFLICT(project,behavior) DO UPDATE SET version=excluded.version, body=excluded.body""",
               (record["project"], record["behavior"], version, body))
    return version


def create(root, pair, policy, baseline):
    with database(root, True) as db:
        require(not db.execute("SELECT 1 FROM cases WHERE project=? AND behavior=?", pair).fetchone(),
                "already registered; read status and history")
        record = dict(project=pair[0], behavior=pair[1], policy=policy, events=[],
                      phase="ready", failures=0, used_ms=0, used_tokens=0, findings={})
        version = save(db, record, "registered", id=uuid.uuid4().hex, base=policy["base"], baseline=baseline)
    return version, record
