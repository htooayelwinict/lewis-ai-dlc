"""Initialize the agent instructions and private record locations for one workspace."""

import fcntl
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

from . import journal, ledger, progress
from .ledger import require
from .process import clean_env


START = "<!-- LEWIS-AI-DLC:START -->"
END = "<!-- LEWIS-AI-DLC:END -->"
BLOCK = f"""{START}
## Lewis AI-DLC

Use Lewis AI-DLC for development and diagnosis. Preserve project rules and approval boundaries.
Before authorized edits, run setup from the trusted controller and read the existing plan,
progress, changes, blockers and relevant lessons. Reuse the authoritative project and store.
Record each logical edit with its task, agent, paths, symbols, reason and pending or actual checks.
Update progress at milestones and handoff. Keep written work separate from verification.
Reconcile staged, unstaged and untracked changes before reporting, handing off or committing.
Keep records private. Preserve repair limits and Type 1 deferral. Log blockers and lessons.
{END}"""

RECORDS = {
    "plan": "Task ID, outcome, owner, dependencies, acceptance check and approvals",
    "progress": "Task ID, state, latest change, remaining work, next action and verification",
    "changes": "Date, agent, change ID, task, paths, symbols, change, reason and evidence",
    "blockers": "Issue ID, affected tasks, evidence, attempts, owner and next action",
    "learnings": "Issue ID, assumption, outcome, applicability and prevention check",
}


def instructions(original, block=BLOCK):
    text = original.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    block = block.replace("\n", newline)
    if START not in text and END not in text:
        separator = newline * 2 if text else ""
        return (text + separator + block + newline).encode()
    fence = ""
    markers = []
    for line in text.splitlines():
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        elif match := re.match(r"^\s*(`{3,}|~{3,})", line):
            fence = match[1]
        elif line in (START, END):
            markers.append(line)
    require(markers == [START, END] and text.count(START) == text.count(END) == 1,
            "repair ambiguous Lewis AI-DLC markers before setup")
    prefix, _, rest = text.partition(START)
    suffix = rest.partition(END)[2]
    return (prefix + block + suffix).encode()


def read_file(path):
    require(path.resolve() == path, f"linked setup path: {path}")
    if not path.exists():
        return None
    info = path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"expected a regular file: {path}")
    return path.read_bytes()


def write_file(path, original, data):
    # Each publication is atomic. Retrying finishes any missing files after interruption.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
    try:
        if original is None:
            os.link(temp, path)
        else:
            require(read_file(path) == original, f"concurrent change at {path}")
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def records(repo, private, args, previous):
    paths = {}
    for item in args.record:
        name, sep, path = item.partition("=")
        require(sep and path and name in RECORDS and name not in paths, "expected unique NAME=PATH")
        paths[name] = repo / path
    for name in RECORDS:
        if previous:
            paths.setdefault(name, Path(previous["records"][name]))
        elif name not in paths:
            existing = repo / "docs" / f"{name}.md"
            reuse = existing.exists() and name == "plan"
            if existing.exists() and name != "plan" and (repo / ".git").exists():
                result = subprocess.run(["git", "check-ignore", "-q", "--", f"docs/{name}.md"],
                                        cwd=repo, env=clean_env(repo), timeout=10)
                require(result.returncode in (0, 1), "cannot check project record privacy")
                reuse = result.returncode == 0
            paths[name] = existing if reuse else private / f"{name}.md"
    require(len(set(paths.values())) == len(paths), "tracking files must be distinct")
    for path in paths.values():
        require(path.resolve() == path and path.parent.is_dir(), f"invalid record path: {path}")
        if not path.exists():
            if previous:
                require(args.check, f"recover missing project record: {path}")
            else:
                require(path.parent == private, "custom paths must name existing records")
        elif path.parent == private:
            ledger.private(path)
        else:
            require(path.is_file(), f"expected a record file: {path}")
    return paths


def controller(args, repo, previous):
    if not args.project:
        return None, False
    ledger.key(args.project, "journal")
    root = ledger.location(args.state)
    with ledger.database(root) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        row = None
        if "journals" in tables:
            row = db.execute("SELECT checksum, body FROM journals WHERE project=?", (args.project,)).fetchone()
        if row:
            require(journal.decode(row)["config"]["repo"] == str(repo), "wrong journal worktree")
        elif previous:
            raise ledger.Refused("recover the existing journal on its authoritative runner")
        source = progress.load(db, args.project)
        require(not source or source["repo"] == str(repo), "wrong source worktree")
        if "speed" in tables:
            plan = db.execute("SELECT checksum, body FROM speed WHERE project=?", (args.project,)).fetchone()
            if plan:
                record = journal.decode(plan)
                require(record["spec"]["repo"] == str(repo), "wrong plan worktree")
                require(not record.get("tracked") or source, "recover authoritative source record")
        for behavior, in db.execute("SELECT behavior FROM cases WHERE project=?", (args.project,)):
            _, case = ledger.read(db, (args.project, behavior))
            require(case["policy"]["repo"] == str(repo), "wrong repair worktree")
    return root, bool(row)


def user_setup(args):
    require(not args.record and not args.project, "project options require --repo")
    home = Path.home().resolve()
    controller = Path(__file__).resolve().parents[1]
    command = f'(cd {shlex.quote(str(controller))} && {shlex.quote(sys.executable)} -B -m dlc setup --repo "$PROJECT_ROOT")'
    block = f"""{START}
## Lewis AI-DLC

Use Lewis AI-DLC for development and diagnosis. Read the workflow at {controller}/WORKFLOW.md.
Respect project rules, approvals and existing pauses. For read-only work skip setup writes.
Before the first authorized edit and on resume, identify the absolute project root,
existing runner and custom record paths. Run the following with PROJECT_ROOT set to that root.
Supply --project and the existing DLC_STATE for supervised journals, and --record for custom logs.

`{command}`

Read and follow both managed project instructions immediately. Update the private change journal
after logical edits and progress at milestones. Check setup with --check and reconcile Git changes
before reporting, handing off or committing. Recover missing history, never silently reset it.
{END}"""
    updates = {}
    for path in (home / ".codex/AGENTS.md", home / ".claude/CLAUDE.md"):
        original = read_file(path)
        target = instructions(original or b"", block)
        if target != original:
            updates[path] = original, target
    if not args.check:
        for path, (original, data) in updates.items():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_file(path, original, data)
    changed = [str(path) for path in updates]
    return dict(ready=not args.check or not changed, missing=changed if args.check else [],
                updated=[] if args.check else changed)


def prepare(args):
    if args.user_setup:
        return user_setup(args)
    repo = args.repo.resolve(strict=True)
    require(repo.is_dir(), "supply the project root")
    private = Path.home().resolve() / ".local/state/lewis-ai-dlc" / ledger.digest(os.fsencode(repo))
    require(private.resolve() == private and not private.is_relative_to(repo),
            "keep tracking state outside the worktree")
    if not private.exists() and args.check:
        return dict(ready=False, missing=["setup"])
    if not args.check:
        private.mkdir(mode=0o700, parents=True, exist_ok=True)
    ledger.private(private, directory=True)
    lock = os.open(private, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH if args.check else fcntl.LOCK_EX)
        return reconcile(repo, private, args)
    finally:
        os.close(lock)


def reconcile(repo, private, args):
    manifest = private / "setup.json"
    pending = private / "pending.json"
    raw = read_file(manifest)
    intent = read_file(pending)
    require(raw is not None or intent is not None or not any(private.iterdir()),
            "recover missing setup manifest before continuing")
    saved = raw if raw is not None else intent
    previous = json.loads(saved) if saved is not None else None
    require(saved is None or previous, "recover damaged setup metadata")
    info = repo.stat()
    identity = [info.st_dev, info.st_ino]
    if previous:
        require(previous["identity"] == identity, "workspace replaced, reconcile project identity")
        if not args.project and previous["project"]:
            args.project = previous["project"]
            args.state = args.state or previous["state"]
        require(previous["repo"] == str(repo) and previous["project"] == args.project,
                "resume with the original project configuration")
    root, enrolled = controller(args, repo, raw)
    if intent and not raw:
        require(not args.record, "resume pending setup with saved paths")
        args.record = [f"{name}={path}" for name, path in previous["records"].items()]
    paths = records(repo, private, args, previous if raw else None)
    config = dict(repo=str(repo), identity=identity, project=args.project, state=str(root) if root else None,
                  records={name: str(path) for name, path in paths.items()})
    require(previous is None or previous == config, "recover the original runner and record paths")
    updates = {}
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = repo / name
        original = read_file(path)
        target = instructions(original or b"")
        if original != target:
            updates[path] = original, target
    for name, path in paths.items():
        if not path.exists():
            updates[path] = None, f"# {name.title()}\n\n{RECORDS[name]}\n".encode()
    if not args.check:
        if root and not enrolled:
            journal.start(root, Namespace(project=args.project, repo=repo, include=None, exclude=[]))
            enrolled = True
        if raw is None and intent is None:
            write_file(pending, None, ledger.encode(config))
        for path, (original, data) in updates.items():
            write_file(path, original, data)
        if raw is None:
            pending.replace(manifest)
    missing = [str(p) for p in updates] if args.check else []
    if args.check and raw is None:
        missing.append("setup")
    if enrolled:
        result = journal.dispatch(root, Namespace(project=args.project, operation="check"))
        missing.extend(result["missing"])
    return dict(config, ready=not missing, missing=missing, journal=enrolled,
                updated=[] if args.check else [str(path) for path in updates])
