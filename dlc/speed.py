"""Reusable build and test evidence. Respect the source gate without advancing repairs."""

import json
import math
import tempfile
import time
import uuid
from contextlib import ExitStack
from pathlib import Path

from . import progress, tasks
from .lease import held, lease
from .ledger import Refused, database, digest, encode, identifier, location, private, require
from .process import check_platform, clean_env, execute, left
from .runner import SupervisorInterrupted, interruption_handlers


def load(db, project):
    require(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speed'").fetchone(),
            "pin a trusted task plan first")
    row = db.execute("SELECT checksum,body FROM speed WHERE project=?", (project,)).fetchone()
    require(row and digest(row[1]) == row[0], "missing or damaged task plan")
    record = json.loads(row[1])
    require(record["project"] == project, "wrong task plan")
    if record.get("tracked"):
        require(progress.load(db, project), "recover authoritative source record before dispatch")
    return record


def save(db, record):
    body = encode(record)
    db.execute("INSERT OR REPLACE INTO speed VALUES (?,?,?)", (record["project"], digest(body), body))


def active(root, runs):
    return runs and runs[-1]["status"] == "running" and held(root / runs[-1]["id"])


def source_version(source):
    return source and source["version"]


def tracked_inputs(files, roots, task):
    """Project both the assembled inventory and launch image onto the same paths."""
    return digest(encode({k: v for k, v in files.items()
                          if progress.under(k, task["inputs"]) and progress.under(k, roots)}))


def pin(root, args, source):
    if source:
        require(progress.snapshot(source)["phase"] == "verification" and
                args.candidate == source["candidate"] and str(args.repo.resolve()) == source["repo"],
                "finish source and repairs, then pin the matching repository and candidate")
        require(progress.inventory(source) == source["manifest"], "changed source, reassemble candidate")
    else:
        require(not args.candidate, "enroll a Type 1 source plan first")
    spec = tasks.load_plan(args.file, args.repo, root)
    require(not source or spec["mode"] == "new", "Type 1 requires a new verification plan")
    if source:
        roots = progress.roots(source)
        expected = {t["id"]: tracked_inputs(source["files"], roots, t) for t in spec["tasks"]}
    entry = spec["tasks"][0]
    # Only initial registration may establish the existing product's baseline.
    origin = None
    if spec["mode"] == "existing" and not args.expect:
        origin = tasks.image(spec, entry, {}, {}, time.monotonic() + entry["seconds"])[0]
    latest, versions = progress.checked(root, args.project)
    require(source_version(latest) == source_version(source)
            and (not latest or progress.snapshot(latest)["phase"] == "verification"),
            "source proof changed during plan preparation")
    with database(root, True) as db:
        require(progress.linked_versions(db, args.project, versions), "linked proof changed")
        now = progress.load(db, args.project)
        require(source_version(now) == source_version(source)
                and (not now or progress.snapshot(now)["phase"] == "verification"),
                "source changed during plan preparation")
        # Additive and opt-in. Version 13 cases, claims and evidence stay untouched.
        db.execute("CREATE TABLE IF NOT EXISTS speed "
                   "(project TEXT PRIMARY KEY, checksum TEXT NOT NULL, body BLOB NOT NULL)")
        if args.expect:
            record = load(db, args.project)
            require(record["plan"] == args.expect, "stale plan version")
            previous = record["spec"]
            require(all(spec[k] == previous[k] for k in ("mode", "repo")), "keep the same project and mode")
            require({t["id"]: t["kind"] for t in spec["tasks"]} ==
                    {t["id"]: t["kind"] for t in previous["tasks"]}, "keep the same task IDs and types")
            require(not any(active(root, runs) for runs in record["runs"].values()), "tasks still running")
            if spec["mode"] == "existing":
                require(previous["tasks"][0] == entry and previous["runtime"] == spec["runtime"],
                        "the existing baseline definition and runtime are immutable")
                origin = record["origin"]
        else:
            require(not db.execute("SELECT 1 FROM speed WHERE project=?", (args.project,)).fetchone(),
                    "already pinned; review next and use --expect PLAN to replace")
            record = dict(project=args.project, runs={}, bindings={})
        for task in spec["tasks"]:
            owner = record["bindings"].setdefault(task["contract"], task["id"])
            require(owner == task["id"], f"equivalent task already assigned to {owner}")
        record.update(plan=uuid.uuid4().hex, spec=spec, origin=origin)
        if source:
            record.update(tracked=True, candidate=source["candidate"], manifest=source["manifest"],
                          roots=roots, tracked_inputs=expected)
        save(db, record)
    return dict(project=args.project, plan=record["plan"], first=entry["id"])


def intact(root, job, deadline):
    directory = root / job["id"]
    try:
        private(directory, True)
        for name, expected in job["logs"].items():
            private(directory / name)
            if tasks.describe(directory / name, deadline)[1] != expected:
                return False
        return all(tasks.artifact(directory / "files", name, deadline) == value
                   for name, value in job["outputs"].items())
    except (OSError, Refused):
        left(deadline)
        return False


def inspect_task(root, record, task, parents, memo, deadline):
    """Return the decision and the exact launch inputs, if applicable."""
    runs = record["runs"].get(task["id"], [])
    if active(root, runs):
        return dict(runs[-1], reason="already claimed. Choose independent work"), None
    missing = [n for n in task["needs"] if parents[n]["status"] != "passed"]
    if missing:
        return dict(status="blocked", reason="requires " + ", ".join(missing)), None
    if record.get("preview") and "." in task["inputs"]:
        # A read reports saved evidence for broad tasks. Only an explicit task may scan the repository.
        deps = {n: parents[n]["key"] for n in task["needs"]}
        for old in reversed(runs):
            if old.get("source_plan") == record["plan"] and old.get("parents") == deps:
                if old["status"] == "passed" and not intact(root, old, deadline):
                    break
                status = "unknown" if old["status"] == "running" else old["status"]
                return dict(old, recorded=True, status=status), None
        return dict(status="ready", reason="check current inputs on explicit request"), None
    baseline = task["kind"] == "baseline"
    if baseline:
        for old in reversed(runs):
            if old["key"] == record["origin"] and old["status"] == "passed":
                require(intact(root, old, deadline), "restore the original baseline evidence")
                return dict(old, historical=True), None
    image = tasks.image(record["spec"], task, parents, memo, deadline)
    if record.get("tracked"):
        require(tracked_inputs(image[2], record["roots"], task) == record["tracked_inputs"][task["id"]],
                "task inputs differ from the assembled candidate")
    key = image[0]
    require(not baseline or key == record["origin"], "restore the pinned baseline inputs before proceeding")
    for old in reversed(runs):
        if old["key"] != key:
            continue
        if old["status"] in ("running", "unknown"):
            return dict(old, status="unknown",
                        reason="uncertain outcome; inspect the run and change relevant inputs before launching"), None
        if old["status"] == "passed" and not intact(root, old, deadline):
            return dict(status="ready", key=key, reason="missing or changed evidence or artifact"), image
        if old["status"] in ("failed", "timeout", "stale"):
            spent = any(r["key"] == key and "diagnostic" in r for r in runs)
            hint = ("diagnostic spent; change relevant inputs" if spent else
                    "inspect this run, then change inputs or supply --fresh EVIDENCE.json once")
            return dict(old, reason=f"{old['reason']}. {hint}"), image
        return old, image
    return dict(status="ready", key=key), image


def board(root, record, goal=None, deadline=None):
    # A new scan, including post-execution validation, always starts empty.
    states, memo = {}, {}
    selected = None
    for task in record["spec"]["tasks"]:
        name = task["id"]
        if goal and name != goal["id"] and name not in goal["needs"]:
            continue
        try:
            limit = deadline if deadline is not None else time.monotonic() + task["seconds"]
            state, image = inspect_task(root, record, task, states, memo, limit)
            left(limit)
        except (OSError, Refused) as exc:
            state, image = dict(status="blocked", reason=str(exc)), None
        states[name] = dict(state, kind=task["kind"], claims=len(record["runs"].get(name, [])))
        if task == goal:
            selected = image
    return states, selected


def next_work(root, record):
    states, _ = board(root, record)
    ready = [name for name, state in states.items() if state["status"] == "ready"]
    full = record["spec"]["tasks"][-1]["id"]
    complete = states[full]["status"] == "passed"
    summary = f"Full task {full} is {states[full]['status']}."
    if ready:
        summary += " Ready now: " + ", ".join(ready)
    elif not complete:
        summary += " Nothing ready. " + " ".join(f"{n}: {s['reason']}" for n, s in states.items()
                                                 if "reason" in s)
    return dict(project=record["project"], plan=record["plan"], tasks=states, next=ready,
                complete=complete, summary=summary)


def diagnostic(path, state, runs):
    require(state["status"] in ("failed", "timeout", "stale") or
            (state["status"] == "passed" and state["kind"] == "focus"),
            "fresh diagnostics require a failure, timeout, restored stale inputs or successful focused check")
    require(not any(r["key"] == state["key"] and "diagnostic" in r for r in runs),
            "diagnostic already spent for these inputs")
    require(path.is_file() and path.stat().st_size <= 4096, "supply a small diagnostic evidence file")
    data = json.loads(path.read_bytes())
    require(set(data) == {"question", "observation"} and
            all(isinstance(v, str) and v.strip() for v in data.values()), "supply a question and new observation")
    data = {k: " ".join(v.split()) for k, v in data.items()}
    require(not any(r.get("diagnostic", {}).get("observation") == data["observation"] for r in runs),
            "supply a new observation")
    return data


def perform(root, record, task, states, image, job):
    start = time.monotonic()
    deadline = start + task["seconds"]
    directory = root / job["id"]
    repo = Path(record["spec"]["repo"])
    key, argv, inputs = image
    job.update(argv=argv, logs={}, outputs={})
    possible_launch = False

    def started(*, possible):
        nonlocal possible_launch
        possible_launch = possible

    try:
        with interruption_handlers():
            temp = location(Path(tempfile.gettempdir()).resolve())
            require(not temp.is_relative_to(repo) and not temp.is_relative_to(root),
                    "keep TMPDIR outside the source and store")
            with tempfile.TemporaryDirectory(dir=temp) as tmp:
                work = Path(tmp) / "work"
                work.mkdir()
                tasks.copy_files(repo, work, inputs, deadline)
                for name in task["artifacts"]:
                    parent = states[name]
                    tasks.copy_files(root / parent["id"] / "files", work, parent["outputs"], deadline)
                require(not any((work / n).exists() for n in task["outputs"]), "output already exists")
                job["exit"] = execute(argv, work, clean_env(tmp), deadline, directory, "task", job["logs"],
                                      on_launch=started)
                if job["exit"] < 0:
                    job.update(status="unknown", reason=f"tool stopped by signal {-job['exit']}")
                    return
                # Recompute the whole prerequisite chain against the original
                # record. The transaction below also checks for new launches.
                _, current = board(root, record, task, deadline)
                if not current or current[0] != key:
                    job.update(status="stale", reason="inputs changed during execution")
                elif job["exit"] != task["expect"]:
                    job.update(status="failed", reason=f"command exited {job['exit']}")
                else:
                    outputs = {n: tasks.artifact(work, n, deadline) for n in task["outputs"]}
                    tasks.copy_files(work, directory / "files", outputs, deadline)
                    job.update(status="passed", outputs=outputs)
            left(deadline)
    except (KeyboardInterrupt, SupervisorInterrupted) as exc:
        job.update(status="unknown", reason=str(exc) or "interrupted")
    except Exception as exc:
        status = "unknown" if possible_launch and "exit" not in job else "failed"
        if isinstance(exc, Refused) and time.monotonic() >= deadline:
            status = "timeout"
        job.update(status=status, reason=str(exc)[:512] or type(exc).__name__)
    finally:
        job["elapsed_ms"] = math.ceil(1000 * (time.monotonic() - start))


def unchanged(old, current, names):
    return old["plan"] == current["plan"] and all(
        old["runs"].get(name) == current["runs"].get(name) for name in names)


def bound(source, record):
    return (record.get("tracked_inputs") and source["candidate"] == record.get("candidate")
            and source["manifest"] == record.get("manifest") and source["repo"] == record["spec"]["repo"]
            and record["spec"]["mode"] == "new")


def source_view(root, source):
    view = dict(progress.snapshot(source), complete=False)
    if view["phase"] != "verification":
        return view
    try:
        with database(root) as db:
            record = load(db, source["project"])
            view["plan"] = record["plan"]
            require(bound(source, record), "pin a verification plan for this candidate")
        if "." not in record["roots"]:
            require(progress.inventory(source) == source["manifest"], "source changed, reassemble candidate")
        board_view = next_work(root, dict(record, preview=True))
        current, _ = progress.checked(root, source["project"])
        if progress.snapshot(current)["phase"] != "verification":
            return dict(progress.snapshot(current), complete=False)
        with database(root) as db:
            current = progress.load(db, source["project"])
            require(source_version(current) == source_version(source), "source changed, read progress again")
            if progress.snapshot(current)["phase"] != "verification":
                return dict(progress.snapshot(current), complete=False)
    except (Refused, OSError) as exc:
        return dict(view, verification="blocked", reason=str(exc))
    statuses = {r["status"] for r in board_view["tasks"].values()}
    status = "complete" if board_view["complete"] else "pending"
    if statuses & {"failed", "timeout", "stale", "unknown"}:
        status = "failed"
    elif not board_view["next"] and "blocked" in statuses and "running" not in statuses:
        status = "blocked"
    return dict(view, verification=status, board=board_view, complete=board_view["complete"],
                next=board_view["next"])


def dispatch(root, args):
    if args.action == "source":
        if args.operation in ("verify", "reconcile"):
            from . import runner
            check_platform()
            return runner.validation(root, args)
        data = json.loads(args.file.read_bytes())
        source = progress.change(root, args.project, args.operation, args.event,
                                 getattr(args, "expect", None), data, getattr(args, "repo", None))
        return source_view(root, source)
    source, versions = progress.checked(root, args.project)
    if args.action == "progress":
        require(source, "no source plan, recover authoritative state if enrolled")
    if source and args.action in ("next", "progress"):
        return source_view(root, source)
    if source and args.action == "task" and progress.snapshot(source)["phase"] != "verification":
        return dict(project=args.project, refused=True, status="deferred", reason="finish source and repairs")
    check_platform()
    if args.action == "plan":
        return pin(root, args, source)
    with database(root) as db:
        record = load(db, args.project)
        require(source_version(progress.load(db, args.project)) == source_version(source),
                "source changed, read next")
    if args.action == "next":
        return next_work(root, record)
    if source:
        require(bound(source, record), "pin a verification plan for this candidate")
        require(progress.inventory(source) == source["manifest"], "source changed, reassemble candidate")
    name = identifier(args.task)
    task = next((t for t in record["spec"]["tasks"] if t["id"] == name), None)
    require(task, "unknown task; use next")
    states, image = board(root, record, task)
    state = states[name]
    result = dict(project=args.project, plan=record["plan"], task=name)
    if not args.fresh and state["status"] not in ("passed", "ready"):
        return dict(result, **state, refused=True, next=next_work(root, record)["next"])
    job = dict(id=uuid.uuid4().hex, status="running")
    if args.fresh:
        job["diagnostic"] = diagnostic(args.fresh, state, record["runs"].get(name, []))
    cached = state["status"] == "passed" and not args.fresh
    # A cache hit and a diagnostic are subject to the same candidate as a cold run.
    if source and progress.inventory(source) != source["manifest"]:
        return dict(result, refused=True, status="changed", reason="source changed during preparation")
    if source:
        checked, latest = progress.checked(root, args.project)
        if (source_version(checked) != source_version(source) or versions != latest
                or progress.snapshot(checked)["phase"] != "verification"):
            return dict(result, refused=True, status="changed", reason="changed repair evidence")
        job.update(source_plan=record["plan"], parents={n: states[n]["key"] for n in task["needs"]})
    with ExitStack() as stack:
        # Never run commands, hash inputs or copy files under the SQLite lock.
        with database(root, not cached) as db:
            current = load(db, args.project)
            now = progress.load(db, args.project)
            if (not progress.linked_versions(db, args.project, versions)
                    or source_version(now) != source_version(source)
                    or now and (progress.snapshot(now)["phase"] != "verification" or not bound(now, current))
                    or not unchanged(record, current, states)):
                return dict(result, refused=True, status="changed", reason="concurrent claim; use next")
            if cached:
                return dict(result, **state, cached=True)
            if args.fresh:
                for other in current["spec"]["tasks"]:
                    if name in other["needs"]:
                        require(not active(root, current["runs"].get(other["id"])),
                                f"defer the diagnostic until {other['id']} finishes")
            job["key"] = image[0]
            owner = current["bindings"].setdefault(job["key"], name)
            require(owner == name, f"these inputs and command already belong to {owner}")
            directory = root / job["id"]
            directory.mkdir()
            stack.enter_context(lease(directory, create=True))
            current["runs"].setdefault(name, []).append(job)
            save(db, current)
        perform(root, record, task, states, image, job)
        if source and job["status"] != "unknown":
            try:
                require(progress.inventory(source) == source["manifest"], "source changed during execution")
                checked, latest = progress.checked(root, args.project)
                require(latest == versions and progress.snapshot(checked)["phase"] == "verification",
                        "repair proof changed during execution")
            except (Refused, OSError) as exc:
                job.update(status="stale", reason=str(exc))
        with database(root, True) as db:
            current = load(db, args.project)
            last = current["runs"][name][-1]
            require(last["status"] == "running" and last["id"] == job["id"], "lost task claim")
            if job["status"] != "unknown":
                now = progress.load(db, args.project)
                if (not progress.linked_versions(db, args.project, versions)
                        or source_version(now) != source_version(source)
                        or now and (progress.snapshot(now)["phase"] != "verification" or not bound(now, current))
                        or not unchanged(record, current, task["needs"])):
                    job.update(status="stale", reason="prerequisite or source changed during execution")
            last.update(job)
            save(db, current)
    return dict(result, **job, cached=False)
