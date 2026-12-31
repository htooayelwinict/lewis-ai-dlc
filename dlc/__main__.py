"""Command interface. Discovery returns a JSON list. Export and hooks use dedicated formats."""

import argparse
import json
import os
import sys
from pathlib import Path

from . import hook, journal, ledger, policy, runner
from .ledger import database, key, location, read, require, save


def parser():
    cli = argparse.ArgumentParser(prog="python3 -m dlc", allow_abbrev=False)
    cli.add_argument("--state", default=os.getenv("DLC_STATE"), help="absolute runner state directory")
    commands = cli.add_subparsers(dest="action", required=True)
    journal.commands(commands)
    discover = commands.add_parser("discover", allow_abbrev=False, help="list local tool commands without running them")
    discover.add_argument("--tool", action="append", default=[], metavar="NAME",
                          help="also look for this executable name (repeatable)")
    setup = commands.add_parser("setup", allow_abbrev=False, help="prepare project tracking for Codex and Claude")
    target = setup.add_mutually_exclusive_group(required=True)
    target.add_argument("--repo", type=Path)
    target.add_argument("--global", dest="user_setup", action="store_true")
    setup.add_argument("--check", action="store_true")
    setup.add_argument("--project", help="use this project on the configured runner")
    setup.add_argument("--record", action="append", default=[], metavar="NAME=PATH")
    commands.add_parser("init", help="create a new private store once")
    commands.add_parser("hook-config", help="print hooks.json for a dedicated Codex profile")
    commands.add_parser("hook", help="handle a PreToolUse event from stdin")
    plan = commands.add_parser("plan", allow_abbrev=False, help="pin a trusted build and test plan")
    plan.add_argument("project")
    plan.add_argument("--repo", required=True, type=Path)
    plan.add_argument("--file", required=True, type=Path)
    plan.add_argument("--expect", help="current plan version for an intentional revision")
    plan.add_argument("--candidate", help="assembled Type 1 source reference")
    commands.add_parser("progress", help="read Type 1 source progress or pinned verification status").add_argument("project")
    source = commands.add_parser("source", allow_abbrev=False).add_subparsers(dest="operation", required=True)
    for operation in ("enroll", "update", "assemble"):
        edit = source.add_parser(operation, allow_abbrev=False)
        edit.add_argument("project")
        edit.add_argument("--event", required=True)
        edit.add_argument("--file", required=True, type=Path)
        if operation == "enroll":
            edit.add_argument("--repo", required=True, type=Path)
        else:
            edit.add_argument("--expect", required=True)
    for operation in ("verify", "reconcile"):
        request = source.add_parser(operation, allow_abbrev=False)
        request.add_argument("project")
        request.add_argument("--expect", required=True)
        request.add_argument("--candidate", required=True)
        request.add_argument("--by", required=True)
        if operation == "verify":
            request.add_argument("--finding", required=True, action="append")
        else:
            request.add_argument("--validation", required=True)
            request.add_argument("--evidence", required=True)
    task = commands.add_parser("task", allow_abbrev=False, help="run or reuse one pinned task")
    task.add_argument("project")
    task.add_argument("task")
    task.add_argument("--fresh", type=Path, metavar="EVIDENCE", help="one bounded diagnostic")
    commands.add_parser("next", help="show ready tasks, evidence and blockers").add_argument("project")
    for action in ("register", "status", "history", "run", "codex", "diagnose", "evidence",
                   "finding", "hold", "review", "authorize", "reconcile", "export", "bind",
                   "recheck", "gate"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        cmd.add_argument("project")
        cmd.add_argument("behavior")
        if action in ("status", "history"):
            continue
        if action == "register":
            cmd.add_argument("--repo", required=True, type=Path)
            cmd.add_argument("--owner", required=True)
            cmd.add_argument("--reviewer", required=True)
            cmd.add_argument("--feature-path", action="append", help="exact permitted replacement file")
            cmd.add_argument("--approval", help="owner approval reference for one feature recovery")
            cmd.add_argument("--original", required=True, type=Path)
            cmd.add_argument("--preserve", required=True, action="append", metavar="NAME=FILE")
            cmd.add_argument("--seconds", default=300, type=float, help="per invocation")
            cmd.add_argument("--wall", type=float, help="total seconds after registration")
            cmd.add_argument("--tokens", type=int, help="total metered coding tokens")
            continue
        cmd.add_argument("--expect", required=True, help="version returned by status")
        if action not in ("gate", "export"):
            cmd.add_argument("--by", required=True, help="coordinator-attested actor ID")
        if action in ("run", "codex", "diagnose"):
            cmd.add_argument("--why", required=True)
            if action == "codex":
                cmd.add_argument("--home", type=Path, required=True)
                cmd.add_argument("--prompt", required=True)
            if action == "run":
                cmd.epilog = "Append -- COMMAND [ARG ...] for one coding invocation."
        if action == "evidence":
            cmd.add_argument("--challenge", required=True)
            cmd.add_argument("--trace", type=Path, required=True)
        if action in ("finding", "hold", "review", "authorize", "reconcile", "bind"):
            cmd.add_argument("--evidence", required=True)
        if action == "finding":
            cmd.add_argument("--id", required=True)
        if action in ("review", "authorize"):
            choice = cmd.add_mutually_exclusive_group(required=True)
            choice.add_argument("--structural" if action == "review" else "--scope", dest="decision")
            choice.add_argument("--decline", action="store_const", dest="decision", const="decline")
            if action == "review":
                choice.add_argument("--feature", type=Path, help="independently reviewed recovery JSON")
        if action == "bind":
            cmd.add_argument("--head", required=True)
        if action == "recheck":
            cmd.add_argument("--base", required=True)
            cmd.set_defaults(why="replay the accepted patch on a descendant base")
        if action == "gate":
            entry = cmd.add_mutually_exclusive_group(required=True)
            entry.add_argument("--github-event", type=Path)
            entry.add_argument("--head")
            cmd.add_argument("--base")
    return cli


def gate(root, record, args):
    head, base = args.head, args.base
    if args.github_event:
        require(base is None, "use either --github-event or --base and --head")
        event = json.loads(args.github_event.read_text())
        pr = event["pull_request"]
        require(event["repository"]["full_name"].lower() == pr["base"]["repo"]["full_name"].lower()
                == record["project"] and pr["state"] == "open", "wrong repository or closed PR")
        head, base = pr["head"]["sha"], pr["base"]["sha"]
    require(record["phase"] == "bound" and record["head"] == head
            and record["policy"]["base"] == base, "unbound or stale head/base")
    runner.verified(root, record, head)
    return dict(allowed=True, project=args.project, behavior=args.behavior, version=args.expect,
                base=base, head=head, tree=record["last_result"]["tree"])


def dispatch(args):
    if args.action == "discover":
        from . import discovery
        return discovery.discover(args.tool)
    if args.action == "setup":
        from . import setup
        return setup.prepare(args)
    root = location(args.state)
    action = args.action
    if action == "init":
        ledger.init(root)
        return {"state": str(root)}
    if action == "journal":
        return journal.dispatch(root, args)
    if action == "review" and args.feature:
        require(args.feature.stat().st_size <= 65536, "recovery proposal exceeds 64 KiB")
        proposal = json.loads(args.feature.read_bytes())
    if action == "hook-config":
        with database(root):
            return hook.config(root)
    if action in ("plan", "task", "next", "source", "progress"):
        from . import speed
        key(args.project, "tasks")
        return speed.dispatch(root, args)
    pair = key(args.project, args.behavior)
    if action == "register":
        return policy.status(*runner.register(root, pair, args))
    if action in ("run", "codex", "diagnose", "recheck"):
        return policy.status(*runner.supervise(root, pair, args))
    # Verification can involve large files and Git. Release the snapshot before
    # that work, then compare the same version again before returning or binding.
    if action in ("bind", "export", "gate", "evidence"):
        with database(root) as db:
            _, snapshot = read(db, pair, args.expect)
        if action == "evidence":
            trace = policy.read_trace(args.trace)
        elif action == "bind":
            require(args.by == snapshot["policy"]["reviewer"] and snapshot["phase"] == "verified",
                    "the designated reviewer must bind a newly verified change")
            runner.verified(root, snapshot, args.head)
        elif action == "gate":
            checked = gate(root, snapshot, args)
        else:
            checked = runner.verified(root, snapshot)
    with database(root, action not in ("status", "history", "export", "gate")) as db:
        version, record = read(db, pair, getattr(args, "expect", None))
        if action == "history":
            return dict(version=version, events=record["events"])
        if action in ("export", "gate"):
            return checked
        if action == "evidence":
            version = policy.evidence(db, record, args.by, trace, args.challenge)
        if action == "finding":
            version = policy.finding(db, record, args.by, args.id, args.evidence)
        if action == "hold":
            version = policy.hold(db, record, args.by, args.evidence)
        if action == "review" and args.feature:
            version = policy.feature_review(db, record, args.by, proposal, args.evidence)
        elif action in ("review", "authorize"):
            version = policy.decide(db, record, action, args.by, args.decision, args.evidence)
        if action == "reconcile":
            version = runner.reconcile(root, db, record, args.by, args.evidence)
        if action == "bind":
            record.update(head=args.head, phase="bound")
            version = save(db, record, "bound", by=args.by, head=args.head,
                           evidence=policy.note(args.evidence))
        return policy.status(version, record)


def main(argv):
    os.umask(0o077)
    cli = parser()
    split = argv.index("--") if "--" in argv else len(argv)
    args = cli.parse_args(argv[:split])
    args.command = argv[split + 1:]
    if (args.action == "run") != bool(args.command):
        cli.error("only run takes a required -- COMMAND [ARG ...]")
    if args.action == "hook":
        return hook.main(args.state)
    try:
        output = dispatch(args)
        if isinstance(output, bytes):
            sys.stdout.buffer.write(output)
            return 0
        print(json.dumps(output, sort_keys=True))
        if args.action == "discover":
            return 0
        if args.action == "setup":
            return int(not output["ready"])
        if args.action == "journal" and args.operation == "check":
            return int(not output["complete"])
        if args.action == "source" and args.operation == "verify":
            return int(output["status"] not in ("passed", "running"))
        if args.action == "task":
            return 2 if output.get("refused") else int(output["status"] != "passed")
        if output.get("phase") in {"review_required", "paused", "terminal", "evidence_required"}:
            print(f"{output['owner']}: {output['reason']}. {output['next']}", file=sys.stderr)
        if args.action == "diagnose":
            return 3 if not output["diagnostic"].get("error") else 1
        if args.action in ("run", "codex", "recheck") and output["phase"] != "verified":
            return 1
        return 0
    except Exception as exc:
        failure = dict(allowed=False, error=str(exc) or type(exc).__name__)
        print(json.dumps(failure), file=sys.stderr if args.action == "export" else sys.stdout)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
