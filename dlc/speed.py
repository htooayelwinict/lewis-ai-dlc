"""Reusable build and test evidence. Never read or advance a repair case."""

import json
import math
import tempfile
import time
import uuid
from contextlib import ExitStack
from pathlib import Path

from . import tasks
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
    return record


def save(db, record):
    body = encode(record)
    db.execute("INSERT OR REPLACE INTO speed VALUES (?,?,?)", (record["project"], digest(body), body))


def active(root, runs):
    return runs and runs[-1]["status"] == "running" and held(root / runs[-1]["id"])


def pin(root, args):
    spec = tasks.load_plan(args.file, args.repo, root)
    entry = spec["tasks"][0]
    # Only initial registration may establish the existing product's baseline.
    origin = None
    if spec["mode"] == "existing" and not args.expect:
        origin = tasks.image(spec, entry, {}, {}, time.monotonic() + entry["seconds"])[0]
    with database(root, True) as db:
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
    baseline = task["kind"] == "baseline"
    if baseline:
        for old in reversed(runs):
            if old["key"] == record["origin"] and old["status"] == "passed":
                require(intact(root, old, deadline), "restore the original baseline evidence")
                return dict(old, historical=True), None
    image = tasks.image(record["spec"], task, parents, memo, deadline)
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


def dispatch(root, args):
    check_platform()
    if args.action == "plan":
        return pin(root, args)
    with database(root) as db:
        record = load(db, args.project)
    if args.action == "next":
        return next_work(root, record)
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
    with ExitStack() as stack:
        # Never run commands, hash inputs or copy files under the SQLite lock.
        with database(root, not cached) as db:
            current = load(db, args.project)
            if not unchanged(record, current, states):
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
        with database(root, True) as db:
            current = load(db, args.project)
            last = current["runs"][name][-1]
            require(last["status"] == "running" and last["id"] == job["id"], "lost task claim")
            if job["status"] != "unknown" and not unchanged(record, current, task["needs"]):
                job.update(status="stale", reason="prerequisite changed during execution")
            last.update(job)
            save(db, current)
    return dict(result, **job, cached=False)
