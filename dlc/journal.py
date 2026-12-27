"""Private, append-only changes and lessons. Journal entries grant no execution rights."""

import hashlib
import json
import stat
import time
from datetime import datetime, timezone
from pathlib import Path

from .git import git, repository
from .ledger import database, digest, encode, identifier, key, require
from .policy import note
from .process import clean_env, left
from .tasks import relative


def commands(parsers):
    actions = parsers.add_parser("journal").add_subparsers(dest="operation", required=True)
    for operation in ("start", "append", "show", "check"):
        cmd = actions.add_parser(operation, allow_abbrev=False)
        cmd.add_argument("project")
        if operation == "start":
            cmd.add_argument("--repo", type=Path, required=True)
            cmd.add_argument("--include", action="append")
            cmd.add_argument("--exclude", action="append", default=[])
        if operation == "append":
            cmd.add_argument("--event", required=True)
            cmd.add_argument("--by", required=True)
            cmd.add_argument("--file", type=Path, required=True)
        if operation == "show":
            cmd.add_argument("--markdown", action="store_true")


def selected(config, name):
    path = Path(name)
    return (any(path.is_relative_to(p) for p in config["include"])
            and not any(path.is_relative_to(p) for p in config["exclude"]))


def worktree_blob(repo, name, algorithm, deadline):
    path = repo / name
    require(path.resolve() == path, f"linked journal path: {name}")
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISDIR(info.st_mode):
        return None  # File replaced by a directory. Its children are tracked separately.
    require(stat.S_ISREG(info.st_mode), f"expected an ordinary file: {name}")
    # Match the index object identity so staging an already logged edit needs no new entry.
    blob = hashlib.new(algorithm, f"blob {info.st_size}\0".encode())
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            left(deadline)
            blob.update(chunk)
    after = path.stat()
    require(info.st_ino == after.st_ino and info.st_ctime_ns == after.st_ctime_ns,
            f"changed during capture: {name}")
    mode = "100755" if info.st_mode & stat.S_IXUSR else "100644"
    return [mode, blob.hexdigest()]


def snapshot(config, paths=None, *, known=()):
    repo = Path(config["repo"])
    deadline = time.monotonic() + 120
    env = clean_env(repo)
    env["GIT_LITERAL_PATHSPECS"] = "1"
    names = set(paths or known)
    index = {}
    args = ["--", *(paths or [])]
    listing = git(repo, env, deadline, "ls-files", "--stage", "-z", *args)
    for line in listing.split(b"\0")[:-1]:
        meta, name = line.decode().split("\t", 1)
        if not selected(config, name) or (paths and name not in names):
            continue
        mode, oid, stage = meta.split()
        require(stage == "0" and mode in ("100644", "100755"), f"unsupported index entry: {name}")
        index[name] = [mode, oid]
    names.update(index)
    if paths is None:
        others = git(repo, env, deadline, "ls-files", "--others", "--exclude-standard", "-z")
        names.update(name for name in others.decode().split("\0") if name and selected(config, name))
    algorithm = "sha1" if len(config["base"]) == 40 else "sha256"
    files = {}
    for name in sorted(names):
        relative(name)
        files[name] = [index.get(name), worktree_blob(repo, name, algorithm, deadline)]
    return files


def start(root, args):
    config = repository(args.repo, time.monotonic() + 10)
    repo = Path(config["repo"])
    require(not repo.is_relative_to(root) and not root.is_relative_to(repo),
            "keep the journal outside the repository")
    prefix = git(repo, clean_env(repo), time.monotonic() + 10, "rev-parse", "--show-prefix")
    require(not prefix.strip(), "supply the worktree root")
    config.pop("objects")
    config.update(include=args.include or ["."], exclude=args.exclude)
    for path in config["include"] + config["exclude"]:
        relative(path)
    baseline = snapshot(config)
    body = encode(dict(config=config, files=baseline))
    with database(root, True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS journals "
                   "(project TEXT PRIMARY KEY, checksum TEXT, body BLOB)")
        db.execute("CREATE TABLE IF NOT EXISTS entries "
                   "(seq INTEGER PRIMARY KEY, project TEXT, event TEXT, checksum TEXT, body BLOB, "
                   "UNIQUE(project,event))")
        require(not db.execute("SELECT 1 FROM journals WHERE project=?", (args.project,)).fetchone(),
                "journal already started")
        db.execute("INSERT INTO journals VALUES (?,?,?)", (args.project, digest(body), body))
    return dict(project=args.project, files=len(baseline), **config)


def decode(row):
    require(row and digest(row[1]) == row[0], "missing or damaged journal")
    return json.loads(row[1])


def validate(entry, entries, config):
    kind = entry["kind"]
    if kind == "change":
        required = {"task", "paths", "symbols", "change", "why", "check"}
        optional = {"behavior", "reverses"}
        paths = entry["paths"]
        require(isinstance(paths, list) and paths and len(set(paths)) == len(paths)
                and all(relative(p).parts and selected(config, p) for p in paths), "invalid scope")
        symbols = entry["symbols"]
        require(isinstance(symbols, list) and all(note(s) for s in symbols), "expected symbols")
        if "reverses" in entry:
            require(entries[entry["reverses"]]["kind"] == "change", "unknown change")
    elif kind == "result":
        required = {"change", "result", "evidence"}
        optional = set()
    else:
        require(kind == "lesson", "expected change, result or lesson")
        required = {"change", "lesson", "applies", "evidence"}
        optional = {"supersedes"}
        if "supersedes" in entry:
            require(entries[entry["supersedes"]]["kind"] == "lesson", "unknown lesson")
    if kind != "change":
        require(entries[entry["change"]]["kind"] == "change", "unknown change")
    fields = entry.keys() - {"kind"}
    require(required <= fields <= required | optional, "unexpected journal fields")
    for field in fields - {"paths", "symbols"}:
        note(entry[field])


def append(root, args, config, entries):
    event = identifier(args.event)
    actor = identifier(args.by)
    require(args.file.stat().st_size <= 65536, "journal input exceeds 64 KiB")
    entry = json.loads(args.file.read_bytes())
    fingerprint = digest(encode([actor, entry]))
    if event in entries:
        require(entries[event]["fingerprint"] == fingerprint, "event ID already used")
        return entries[event]
    validate(entry, entries, config)
    if entry["kind"] == "change":
        entry["files"] = snapshot(config, entry["paths"])
    entry.update(event=event, by=actor, fingerprint=fingerprint,
                 date=datetime.now(timezone.utc).isoformat())
    body = encode(entry)
    with database(root, True) as db:
        count, = db.execute("SELECT count(*) FROM entries WHERE project=?", (args.project,)).fetchone()
        require(count == len(entries), "journal changed during capture, reconcile and retry")
        db.execute("INSERT INTO entries(project,event,checksum,body) VALUES(?,?,?,?)",
                   (args.project, event, digest(body), body))
    return entry


def matches_index(repo, name, index, work, deadline):
    if not index or not work or index[0] != work[0]:
        return False
    # Git attributes may normalize the bytes on staging. Preserve raw worktree evidence.
    oid = git(repo, clean_env(repo), deadline, "hash-object", "--", name).decode().strip()
    return oid == index[1]


def check(starting, entries):
    expected = starting["files"]
    for entry in entries.values():
        expected.update(entry.get("files", {}))
    current = snapshot(starting["config"], known=expected)
    repo = Path(starting["config"]["repo"])
    deadline = time.monotonic() + 120
    missing = []
    for name in sorted(expected.keys() | current.keys()):
        index, work = current.get(name, [None, None])
        old_index, old_work = expected.get(name, [None, None])
        if work != old_work:
            missing.append(name)
        elif index not in (old_index, old_work) and not matches_index(repo, name, index, work, deadline):
            missing.append(name)
    return dict(complete=not missing, missing=missing)


def markdown(project, journal, entries):
    lines = [f"# {project} change journal", "", "Base " + journal["config"]["base"]]
    for event, entry in entries.items():
        lines.extend(["", f"## {entry['date']} · {event} · {entry['kind']} · {entry['by']}", ""])
        for name, value in entry.items():
            if name not in {"files", "fingerprint", "event", "date", "kind", "by"}:
                lines.append(f"- **{name}** {note(value) if isinstance(value, str) else ', '.join(value)}")
    return ("\n".join(lines) + "\n").encode()


def dispatch(root, args):
    key(args.project, "journal")
    if args.operation == "start":
        return start(root, args)
    with database(root) as db:
        project = (args.project,)
        journal = decode(db.execute("SELECT checksum,body FROM journals WHERE project=?", project).fetchone())
        rows = db.execute("SELECT event,checksum,body FROM entries WHERE project=? ORDER BY seq", project)
        entries = {event: decode(row) for event, *row in rows}
    if args.operation == "append":
        return append(root, args, journal["config"], entries)
    if args.operation == "check":
        return check(journal, entries)
    if args.markdown:
        return markdown(args.project, journal, entries)
    return dict(project=args.project, entries=list(entries.values()), **journal["config"])
