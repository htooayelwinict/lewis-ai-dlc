"""Reserve before starting work. Never run submitted code inside a transaction."""

import json
import math
import os
import platform
import re
import signal
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

from . import hook, ledger, policy, progress
from .git import Snapshot, descendant, inspect_commit, repository
from .lease import lease
from .ledger import Refused, database, digest, private, read, require, save
from .process import Meter, check_platform, clean_env, execute, left
from .tasks import relative


@contextmanager
def workspace(root):
    # Anonymous work files live outside the authoritative store. Git metadata stays private.
    temp = ledger.location(Path(tempfile.gettempdir()).resolve())
    require(not temp.is_relative_to(root), "TMPDIR must be outside the state directory")
    with tempfile.TemporaryDirectory(dir=temp) as work, tempfile.TemporaryDirectory(dir=root) as storage:
        yield Path(work), Path(storage)


def runtime():
    return digest(ledger.encode([sys.version, platform.system(), platform.release(), platform.machine(),
                                 sys.executable, digest(Path(sys.executable).read_bytes())]))


def checkout_permissions(snapshot):
    """Pin the permission bits visible to checks that a Git tree omits."""
    paths = snapshot.git("ls-files", "-z").split(b"\0")
    modes = {}
    for path in paths:
        if path:
            left(snapshot.deadline)
            name = os.fsdecode(path)
            modes[name] = (snapshot.cwd / name).lstat().st_mode & 0o777
    return digest(ledger.encode(modes))


def verify(snapshot, rules, directory, result, *, baseline=False, prefix=""):
    result["runtime"] = runtime()
    checks = result["checks"]
    tree = snapshot.git("write-tree").decode().strip()
    if not baseline and not prefix:
        result["permissions"] = checkout_permissions(snapshot)
    for name in ["original", *sorted(set(rules["checks"]) - {"original"})]:
        with tempfile.TemporaryDirectory(dir=snapshot.cwd.parent) as home:
            code = execute([sys.executable, "-I", "-B", "-c", rules["checks"][name]],
                           snapshot.cwd, clean_env(home), snapshot.deadline,
                           directory, prefix + name, result["logs"])
        checks[name] = {0: "pass", 10: "fail"}.get(code, "error")
        require(code in (0, 10), f"check {name} exited {code}; no product verdict")
        require(snapshot.snapshot() == tree, f"check {name} modified the candidate")
        if "permissions" in result:
            require(checkout_permissions(snapshot) == result["permissions"],
                    f"check {name} changed file permissions")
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
    with progress.registration_guard(root, pair[0], registering=True):
        return register_baseline(root, pair, args)


def register_baseline(root, pair, args):
    with database(root) as db:
        source = progress.load(db, pair[0])
        if source:
            require(source["candidate"] and str(args.repo.resolve()) == source["repo"],
                    "defer repair registration until assembly in the matching repository")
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
    if args.feature_path or args.approval is not None:
        paths = args.feature_path
        require(paths and len(set(paths)) == len(paths) and all(relative(p).parts for p in paths),
                "supply unique feature files and owner approval")
        rules["feature"] = dict(paths=sorted(paths), approval=policy.note(args.approval))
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
    if active["redesign"] and record.get("recovery"):
        snapshot.require_scope(record["policy"]["feature"]["paths"])
        require(all(e["result"].get("patch") != result["patch"] for e in record["events"]
                    if e["event"] == "finished"), "replacement repeats a failed patch")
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
        evidence = progress.checked(root, pair[0])
        start = time.monotonic()
        with database(root, True) as db:
            _, record = read(db, pair, args.expect)
            progress.reserve_repair(db, record, args, attempt, evidence)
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


def proof_logs(directory, rules, result, prefix=""):
    private(directory, True)
    required = {prefix + name + suffix for name in rules["checks"] for suffix in (".out", ".err")}
    require(required <= result["logs"].keys(), "incomplete check logs")
    for name, expected in result["logs"].items():
        path = directory / name
        private(path)
        require(digest(path.read_bytes()) == expected, f"missing or damaged evidence: {name}")


def verified(root, record, head=None):
    require(record["phase"] in {"verified", "bound"}, policy.NEXT[record["phase"]])
    rules, result = record["policy"], record["last_result"]
    require(result["tested"] and not result.get("error") and
            result["checks"] == dict.fromkeys(rules["checks"], "pass"), "incomplete proof")
    directory = root / result["id"]
    proof_logs(directory, rules, result)
    path = directory / "candidate.diff"
    private(path)
    data = path.read_bytes()
    require(digest(data) == result["patch"], "missing or damaged evidence: candidate.diff")
    if head is not None:
        inspect_commit(rules, head, result["tree"], time.monotonic() + 5)
    return data


def check_validation(root, claim, name, case):
    result = claim["results"][name]
    require(result["tested"] and result["runtime"] == claim["runtime"]
            and result["checks"] == dict.fromkeys(case["policy"]["checks"], "pass")
            and not result.get("error") and claim["attempts"][name] == case["last_result"]["id"],
            "incomplete candidate proof")
    proof_logs(root / claim["id"], case["policy"], result, name + "_")


def validation_cases(db, project, names):
    pairs = {name: read(db, (project, name)) for name in names}
    return ({k: v for k, (v, _) in pairs.items()}, {k: c for k, (_, c) in pairs.items()})


def link_validation(source, claim, case, version):
    name = case["behavior"]
    source["queue"][name].update(
        resolution="supervised candidate checks passed", validation=claim["id"],
        candidate=source["candidate"], verified_case=version, patch_paths=claim["paths"],
        attempt=claim["attempts"][name], inputs=claim["inputs"][name],
        proof=progress.identity(case, claim["runtime"]))


def complete_validation(db, source, claim, cases):
    for name, case in cases.items():
        require(case.pop("validation") == claim["id"], "lost validation claim")
        case["used_ms"] += claim["elapsed_ms"]
        version = save(db, case, "validation_finished", validation=claim["id"], status=claim["status"],
                       candidate=claim["candidate"], elapsed_ms=claim["elapsed_ms"],
                       result=claim["results"].get(name), reason=claim.get("reason"))
        if claim["status"] == "passed":
            link_validation(source, claim, case, version)
    source["validations"][claim["id"]] = claim
    progress.save(db, source)
    return dict(claim, version=source["version"])


def reconcile_validation(root, args):
    with database(root, True) as db:
        source = progress.load(db, args.project)
        require(source["version"] == args.expect and source["candidate"] == args.candidate, "stale source")
        claim = source["validations"][args.validation]
        require(claim["status"] == "running", "no pending validation")
        _, cases = validation_cases(db, args.project, claim["names"])
        require(all(c["policy"]["owner"] == args.by for c in cases.values()), "requires each owner")
        with lease(root / claim["id"]):
            claim.update(status="unknown", reason=policy.note(args.evidence),
                         elapsed_ms=math.ceil(1000 * claim["limit"]))
            return complete_validation(db, source, claim, cases)


def dependency_versions(source, names, linked):
    """Retain only the supervised prerequisites of this group, including transitive ones."""
    pending = list(names)
    seen = set()
    while pending:
        for key in source["queue"][pending.pop()]["needs"]:
            if key not in seen:
                seen.add(key)
                pending.append(key)
    return {k: linked[k] for k in seen if k in linked}


def validation(root, args):
    """One explicit, leased check of a frozen assembly. No editor or new repair allowance."""
    from . import tasks
    if args.operation == "reconcile":
        return reconcile_validation(root, args)
    names = sorted(progress.strings(args.finding))
    source, linked = progress.checked(root, args.project)
    require(source and source["candidate"] == args.candidate, "assemble this candidate first")
    with database(root) as db:
        versions, cases = validation_cases(db, args.project, names)
    require(len({c["policy"]["owner"] for c in cases.values()}) == 1,
            "group verification requires one common recovery owner")
    for name, case in cases.items():
        require(case["policy"]["reviewer"] == args.by and case["phase"] in ("verified", "bound")
                and case["policy"]["repo"] == source["repo"], "requires reviewer and verified cases")
        require(all(source["queue"][n].get("resolution") for n in source["queue"][name]["needs"]),
                "resolve prerequisite findings first")
    machine = runtime()
    attempts = {k: c["last_result"]["id"] for k, c in cases.items()}
    signature = {k: progress.identity(c, machine) for k, c in cases.items()}
    key = digest(ledger.encode([source["project"], source["manifest"], signature,
                                {k: progress.issue_inputs(source, source["queue"][k], source["files"], [])
                                 for k in names}]))
    for old in source.get("validations", {}).values():
        if old["key"] == key:
            require(old["candidate"] == args.candidate, "same snapshot under another name, inspect original claim")
            return duplicate_validation(root, args, source, old, cases, versions, linked)
    require(source["version"] == args.expect and all(not source["queue"][k].get("resolution") for k in names),
            "use current source version and unresolved findings")
    limit = min(min(c["policy"]["seconds"], policy.remaining(c)[0] / 1000) for c in cases.values())
    require(limit > 0, "verification budget exhausted")
    with workspace(root) as (scratch, storage), ExitStack() as stack:
        deadline = time.monotonic() + min(30, limit)
        snapshot = Snapshot(cases[names[0]]["policy"], scratch, storage, deadline)
        paths, _ = progress.compose(root, source, cases, snapshot)
        snapshot.cwd = scratch / "assembled"
        snapshot.cwd.mkdir()
        snapshot.env["GIT_WORK_TREE"] = str(snapshot.cwd)
        snapshot.git("read-tree", "--empty")
        tasks.copy_files(Path(source["repo"]), snapshot.cwd, source["files"], deadline)
        tree = snapshot.snapshot()
        inputs = {k: progress.issue_inputs(source, source["queue"][k], source["files"], paths) for k in names}
        claim = dict(id=uuid.uuid4().hex, key=key, names=names, by=args.by, expected=args.expect,
                     attempts=attempts, inputs=inputs, paths=paths, runtime=machine, tree=tree,
                     dependencies=dependency_versions(source, names, linked),
                     candidate=args.candidate, manifest=source["manifest"], limit=limit,
                     status="running", results={})
        directory = root / claim["id"]
        require_current(root, source, cases, machine, linked)
        with database(root, True) as db:
            current = progress.load(db, args.project)
            existing = next((v for v in current.get("validations", {}).values() if v["key"] == key), None)
            if not existing:
                require(current["version"] == args.expect and
                        progress.linked_versions(db, args.project, {**versions, **linked}), "stale claim")
                progress.guard_jobs(db, root, args.project, current, None)
                directory.mkdir()
                stack.enter_context(lease(directory, create=True))
                for name, case in cases.items():
                    case["validation"] = claim["id"]
                    versions[name] = save(db, case, "validation_reserved", validation=claim["id"],
                                          by=args.by, candidate=args.candidate, attempt=attempts[name],
                                          limit=limit, manifest=source["manifest"])
                source.setdefault("validations", {})[claim["id"]] = claim
                progress.save(db, source)
        if existing:
            # A concurrent reservation won. Validate its receipt outside the lock.
            return validation(root, args)
        start = time.monotonic()
        snapshot.deadline = start + limit
        try:
            with interruption_handlers():
                for name, case in cases.items():
                    require_current(root, source, cases, machine, linked)
                    with database(root) as db:
                        require(progress.linked_versions(db, args.project, versions), "case changed")
                    result = claim["results"][name] = dict(logs={}, checks={})
                    verify(snapshot, case["policy"], directory, result, prefix=name + "_")
                    require(tasks.sources(snapshot.cwd, ["."], {}, snapshot.deadline) == source["files"],
                            "verification changed the snapshot")
                claim["status"] = "failed" if any(r.get("error") for r in claim["results"].values()) else "passed"
                if claim["status"] == "passed":
                    for name, case in cases.items():
                        check_validation(root, claim, name, case)
                require_current(root, source, cases, machine, linked)
                left(snapshot.deadline)
        except (Exception, KeyboardInterrupt) as exc:
            claim.update(status="stale", reason=str(exc)[:512] or type(exc).__name__)
        claim["elapsed_ms"] = math.ceil(1000 * (time.monotonic() - start))
        with database(root, True) as db:
            current = progress.load(db, args.project)
            actual, cases = validation_cases(db, args.project, names)
            if (actual != versions or current["version"] != source["version"]
                    or not progress.linked_versions(db, args.project, linked)
                    or claim["elapsed_ms"] > limit * 1000):
                claim.update(status="stale", reason="verification inputs, authority or budget changed")
            return complete_validation(db, current, claim, cases)


def require_current(root, source, cases, machine, linked):
    require(progress.inventory(source) == source["manifest"] and runtime() == machine,
            "changed assembly or runtime")
    for case in cases.values():
        verified(root, case)
    current, versions = progress.checked(root, source["project"])
    require(current["version"] == source["version"] and versions == linked
            and progress.snapshot(current)["queued"] == progress.snapshot(source)["queued"],
            "source or linked proof changed")


def duplicate_validation(root, args, source, claim, cases, versions, linked):
    from .lease import held
    restore = claim["status"] == "passed" and any(
        source["queue"][name].get("validation") != claim["id"] for name in cases)
    if restore:
        require(args.expect == source["version"] and
                all(not source["queue"][name].get("resolution") for name in cases),
                "restore only unresolved findings at the current source version")
        require(claim["manifest"] == source["manifest"] and claim["names"] == sorted(cases)
                and claim["by"] == args.by and claim.get("dependencies", {}) ==
                dependency_versions(source, cases, linked), "changed group or prerequisite evidence")
    else:
        require(args.expect in (source["version"], claim["expected"], claim.get("restored_from")),
                "stale source version")
    if claim["status"] == "running":
        require(held(root / claim["id"]), "unknown validation outcome, reconcile first")
    else:
        require(claim["status"] in ("passed", "failed"), "reconcile changed inputs or unknown outcome")
        require(progress.inventory(source) == source["manifest"], "assembly changed")
        for name, case in cases.items():
            verified(root, case)
            if claim["status"] == "passed":
                require(claim["inputs"][name] == progress.issue_inputs(
                    source, source["queue"][name], source["files"], claim["paths"]), "changed proof inputs")
                check_validation(root, claim, name, case)
            else:
                proof_logs(root / claim["id"], case["policy"], claim["results"][name], name + "_")
    if restore:
        # Validate retained bytes and live links outside the write transaction.
        require_current(root, source, cases, claim["runtime"], linked)
    with database(root, restore) as db:
        current = progress.load(db, args.project)
        require(current["version"] == source["version"]
                and progress.linked_versions(db, args.project, versions)
                and progress.linked_versions(db, args.project, linked), "validation changed, read progress")
        if restore:
            progress.guard_jobs(db, root, args.project, current, None)
            for name, case in cases.items():
                link_validation(source, claim, case, versions[name])
            claim["restored_from"] = source["version"]
            progress.save(db, source)
    return dict(claim, version=source["version"])
