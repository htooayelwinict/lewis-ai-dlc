"""Synchronous Codex PreToolUse handler. Run this file with isolated Python."""

import json
import os
import re
import shlex
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dlc.ledger import database, digest, key, location, read, require
from dlc.lease import held


def config(root):
    command = shlex.join([sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), str(root)])
    handler = dict(type="command", command=command, timeout=3)
    return {"hooks": {"PreToolUse": [{"hooks": [handler]}]}}


def safe_path(value, cwd):
    path = Path(value)
    return (re.fullmatch(r"[a-zA-Z0-9_./-]+", value) and not value.startswith("-")
            and not path.is_absolute() and ".." not in path.parts and path.parts
            and not any(p in (".git", ".codex") or p.startswith(".env") for p in path.parts)
            and (cwd / path).resolve().is_relative_to(cwd))


def diagnostic(command, cwd):
    if command in ("pwd", "ls", "ls -l", "ls -la"):
        return True
    match = re.fullmatch(r"(?:cat|head|tail|wc -l) ([^ ]+)", command)
    return bool(match and safe_path(match[1], cwd))


def patch_paths(command, cwd):
    lines = command.splitlines()
    require(lines and lines[0] == "*** Begin Patch" and lines[-1] == "*** End Patch",
            "expected an apply_patch payload")
    count = 0
    for line in lines[1:-1]:
        if line.startswith("*** ") and line != "*** End of File":
            match = re.fullmatch(r"\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)", line)
            require(match and safe_path(match[1], cwd), "unsafe patch path")
            count += 1
    require(count, "missing patch target")


def check(root, pair, attempt, event):
    import time

    require(event["hook_event_name"] == "PreToolUse", "unexpected hook event")
    tool = event["tool_name"]
    args = event["tool_input"]
    cwd = Path.cwd()
    require(Path(event["cwd"]).resolve() == cwd and isinstance(args, dict), "wrong hook context")
    for name in ("workdir", "cwd"):
        require(args.get(name) in (None, ".", str(cwd)), "unexpected work directory")
    command = args.get("command")
    require(isinstance(command, str), "unsupported tool or arguments")
    shell = tool in {"Bash", "shell", "shell_command", "exec_command"}
    with database(root, write=not shell) as db:
        _, record = read(db, pair)
        if shell and diagnostic(command, cwd):
            return
        require(tool == "apply_patch", "only literal diagnostics and one apply_patch are allowed")
        run = record.get("active")
        require(record["phase"] == "running" and run and run["mode"] == "codex"
                and attempt == run["id"] and str(cwd) == run["scratch"]
                and time.time() < run["deadline"] and held(root / attempt),
                "no live Codex reservation for this checkout")
        patch_paths(command, cwd)
        claimed = db.execute("INSERT OR IGNORE INTO claims VALUES (?,?)",
                             (attempt, digest(command.encode()))).rowcount
        require(claimed == 1, "the one patch call has been spent")


def main(path):
    try:
        event = json.loads(sys.stdin.buffer.read(1024 * 1024 + 1))
        pair = key(os.environ["DLC_PROJECT"], os.environ["DLC_BEHAVIOR"])
        check(location(path), pair, os.environ.get("DLC_RUN"), event)
        print("{}")
        return 0
    except Exception as exc:
        reason = "DLC denied tool: " + str(exc)[:240]
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                          "permissionDecision": "deny", "permissionDecisionReason": reason}}))
        print(reason, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else None))
