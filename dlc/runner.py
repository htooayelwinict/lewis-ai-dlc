"""Reserve before starting work. Never run submitted code inside a transaction."""

import json
import math
import re
import signal
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

from . import hook, ledger, policy
from .git import Snapshot, descendant, inspect_commit, repository
from .lease import lease
from .ledger import Refused, database, digest, private, read, require, save
from .process import Meter, check_platform, clean_env, execute, left


@contextmanager
def workspace(root):
    # Anonymous work files live outside the authoritative store. Git metadata stays private.
    temp = ledger.location(Path(tempfile.gettempdir()).resolve())
    require(not temp.is_relative_to(root), "TMPDIR must be outside the state directory")
    with tempfile.TemporaryDirectory(dir=temp) as work, tempfile.TemporaryDirectory(dir=root) as storage:
        yield Path(work), Path(storage)


def verify(snapshot, rules, directory, result, *, baseline=False, prefix=""):
    checks = result["checks"]
    tree = snapshot.git("write-tree").decode().strip()
    for name in ["original", *sorted(set(rules["checks"]) - {"original"})]:
        with tempfile.TemporaryDirectory(dir=snapshot.cwd.parent) as home:
            code = execute([sys.executable, "-I", "-B", "-c", rules["checks"][name]],
                           snapshot.cwd, clean_env(home), snapshot.deadline,
                           directory, prefix + name, result["logs"])
        checks[name] = {0: "pass", 10: "fail"}.get(code, "error")
        require(code in (0, 10), f"check {name} exited {code}; no product verdict")
        require(snapshot.snapshot() == tree, f"check {name} modified the candidate")
    if baseline:
        require(checks["original"] == "fail" and
                all(v == "pass" for k, v in checks.items() if k != "original"),
                "baseline must reproduce the original failure and pass preserved checks")
    else:
        result["tested"] = True
        failed = [name for name, value in checks.items() if value == "fail"]
        if failed:
            result["error"] = "failed: " + ", ".join(failed)


def register(root, pair, args):
    check_platform()
    with database(root) as db:
        require(not db.execute("SELECT 1 FROM cases WHERE project=? AND behavior=?", pair).fetchone(),
                "already registered; use status")
    owner, reviewer = map(ledger.identifier, (args.owner, args.reviewer))
    require(owner != reviewer, "owner and reviewer must differ")
    require(0 < args.seconds <= 86400 and (args.wall is None or 0 < args.wall <= 604800)
            and (args.tokens is None or 0 < args.tokens <= 10**12), "invalid budget")
    checks = {"original": args.original}
    for item in args.preserve:
        name, sep, path = item.partition("=")
        require(sep and ledger.identifier(name) not in {*checks, "coding"}, "expected unique name=path")
        checks[name] = Path(path)
    for name, path in checks.items():
        require(0 < path.stat().st_size <= 65536, "checks must be 1 to 65536 bytes")
        checks[name] = path.read_text(encoding="utf-8")
        compile(checks[name], name, "exec")
    start = time.monotonic()
    deadline = start + args.seconds
    rules = repository(args.repo, deadline)
    repo = Path(rules["repo"])
    require(not repo.is_relative_to(root) and not root.is_relative_to(repo),
            "repository and ledger must be separate")
    rules.update(checks=checks, owner=owner, reviewer=reviewer, seconds=args.seconds,
                 wall_ms=math.ceil(1000 * (args.wall or 4 * args.seconds)), tokens=args.tokens)
    baseline = dict(id=uuid.uuid4().hex, checks={}, logs={})
    directory = root / baseline["id"]
    directory.mkdir()
    with workspace(root) as (scratch, storage):
        verify(Snapshot(rules, scratch, storage, deadline), rules, directory, baseline, baseline=True)
    baseline["elapsed_ms"] = math.ceil(1000 * (time.monotonic() - start))
    return ledger.create(root, pair, rules, baseline)


def codex_command(root, record, home, prompt, env):
    home = home.resolve(strict=True)
    require(not home.is_relative_to(root) and not home.is_relative_to(record["policy"]["repo"]),
            "use a separate trusted Codex home")
    require(json.loads((home / "hooks.json").read_text()) == hook.config(root),
            "missing or stale hooks.json; install and trust hook-config in this dedicated profile")
    env.update(CODEX_HOME=str(home), DLC_RUN=record["active"]["id"],
               DLC_PROJECT=record["project"], DLC_BEHAVIOR=record["behavior"])
    instruction = ("Make one change using exactly one apply_patch call, combining all files. "
                   "Shell diagnostics are limited to pwd, ls and cat/head/tail of a relative file. "
                   "The supervisor runs checks. Do not run other tools or retry.\n")
    return ["codex", "exec", "--ephemeral", "--json", "--sandbox", "workspace-write",
            "--no-subagents", "--skip-git-repo-check", "--enable", "hooks",
            "-c", "sandbox_workspace_write.exclude_slash_tmp=true",
            "-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true", instruction + prompt]


def run_candidate(root, pair, version, record, args, directory, snapshot, result):
    active = record["active"]
    home = snapshot.cwd.parent / "home"
    home.mkdir()
    env = clean_env(home)
    is_codex = active["mode"] == "codex"
    argv = codex_command(root, record, args.home, args.prompt, env) if is_codex else args.command
    meter = Meter(active["tokens"]) if is_codex or active["tokens"] is not None else None

    def editor_launch(*, possible):
        if possible:
            result["tokens"] = None
            result.pop("unchanged")
        else:
            result.update(unchanged=True, tokens=0)

    try:
        result["exit"] = execute(argv, snapshot.cwd, env, snapshot.deadline,
                                 directory, "coding", result["logs"], meter, on_launch=editor_launch)
    finally:
        # An overrun interrupts the stream inside feed(), before finish() can run.
        if meter and meter.limit and meter.tokens and meter.tokens > meter.limit:
            result["tokens"] = meter.tokens
    if meter:
        result["tokens"] = meter.finish()
    tree, patch = snapshot.candidate()
    if patch:
        result.update(tree=tree, patch=digest(patch))
        with (directory / "candidate.diff").open("xb") as file:
            file.write(patch)
    require(result["exit"] == 0, f"coding command exited {result['exit']}")
    if not patch:
        result["unchanged"] = True
        raise Refused("no change; no product verdict")
    with database(root) as db:
        read(db, pair, version)
        if is_codex:
            claim = db.execute("SELECT patch FROM claims WHERE attempt=?", (active["id"],)).fetchone()
            require(claim, "no authorized Codex patch call was observed")
            result["hook_patch"] = claim[0]
    snapshot.replay(tree, patch)
    verify(snapshot, record["policy"], directory, result)


def recheck(root, previous, target, directory, scratch, storage, deadline, result):
    patch = verified(root, previous)
    descendant(previous["policy"], target, deadline)
    rules = dict(previous["policy"], base=target)
    snapshot = Snapshot(rules, scratch, storage, deadline)
    result["baseline"] = {}
    baseline = dict(checks=result["baseline"], logs=result["logs"])
    verify(snapshot, rules, directory, baseline, baseline=True, prefix="_base-")
    base_tree = snapshot.git("write-tree").decode().strip()
    tree = snapshot.replay(None, patch)
    require(tree != base_tree, "patch no longer changes the base")
    result.update(tree=tree, patch=digest(patch))
    (directory / "candidate.diff").write_bytes(patch)
    verify(snapshot, rules, directory, result)


class SupervisorInterrupted(Exception):
    """Stop supervision even inside selectors, which swallow InterruptedError."""


@contextmanager
def interruption_handlers():
    def interrupt(signum, frame):
        raise SupervisorInterrupted(f"supervisor received signal {signum}")

    old = {sig: signal.signal(sig, interrupt) for sig in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)


def supervise(root, pair, args):
    check_platform()
    attempt = uuid.uuid4().hex
    directory = root / attempt
    with database(root) as db:
        _, previous = read(db, pair, args.expect)
    target = getattr(args, "base", None)
    if args.action == "recheck":
        require(re.fullmatch("[0-9a-f]+", target) and len(target) == len(previous["policy"]["base"]),
                "expected a full lowercase commit ID")
    with workspace(root) as (scratch, storage), ExitStack() as stack:
        start = time.monotonic()
        with database(root, True) as db:
            _, record = read(db, pair, args.expect)
            version = policy.reserve(db, record, attempt, args.by, args.why, args.action,
                                     scratch / "work", target)
            directory.mkdir()
            stack.enter_context(lease(directory, create=True))
        deadline = start + record["active"]["limit"]
        result = dict(logs={}, checks={}, tokens=0, unchanged=True)
        try:
            with interruption_handlers():
                if args.action == "recheck":
                    recheck(root, previous, target, directory, scratch, storage, deadline, result)
                else:
                    snapshot = Snapshot(record["policy"], scratch, storage, deadline)
                    if args.action == "diagnose":
                        verify(snapshot, record["policy"], directory, result, baseline=True)
                    else:
                        run_candidate(root, pair, version, record, args, directory, snapshot, result)
                left(deadline)
        except (Exception, KeyboardInterrupt) as exc:
            result["error"] = str(exc)[:512] or type(exc).__name__
        result["elapsed_ms"] = math.ceil(1000 * (time.monotonic() - start))
        with database(root, True) as db:
            _, record = read(db, pair, version)
            version = policy.finish(db, record, attempt, result)
    return version, record


def reconcile(root, db, record, actor, detail):
    require(actor == record["policy"]["owner"], "only the owner can reconcile")
    detail = policy.note(detail)
    if record["phase"] == "paused":
        record.pop("incident")
        record.update(phase="ready", reason=None)
    else:
        require(record["phase"] == "running", policy.NEXT[record["phase"]])
        active = record["active"]
        with lease(root / active["id"]):
            # Never signal a saved PID. A lost result cannot safely be reconstructed.
            policy.finish(db, record, active["id"], dict(
                elapsed_ms=math.ceil(active["limit"] * 1000), tokens=None, logs={}, checks={},
                error="interrupted; unknown outcome"))
    return save(db, record, "reconciled", by=actor, evidence=detail)


def verified(root, record, head=None):
    require(record["phase"] in {"verified", "bound"}, policy.NEXT[record["phase"]])
    rules, result = record["policy"], record["last_result"]
    require(result["tested"] and not result.get("error") and
            result["checks"] == dict.fromkeys(rules["checks"], "pass"), "incomplete proof")
    directory = root / result["id"]
    private(directory, True)
    for name, expected in {**result["logs"], "candidate.diff": result["patch"]}.items():
        path = directory / name
        private(path)
        data = path.read_bytes()
        require(digest(data) == expected, f"missing or damaged evidence: {name}")
    if head is not None:
        inspect_commit(rules, head, result["tree"], time.monotonic() + 5)
    return data
